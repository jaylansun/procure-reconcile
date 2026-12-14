//! 只允许当前实例的受认证业务 API。凭据、磁盘路径和任意 URL 不向 WebView 暴露。
use super::*;
use reqwest::{RequestBuilder, Response};
use serde_json::Value;
use std::io::{ErrorKind, Write};
use tauri::ipc::{InvokeBody, Request as IpcRequest};

fn route(path: &str, method: &str) -> AppResult<Method> {
    let denied = || error("INVALID_ROUTE", "此操作不在桌面端允许的请求范围内。");
    if path.len() > 8192 || path.contains('#') || path.chars().any(char::is_control) {
        return Err(denied());
    }
    let mut segments = path
        .split('?')
        .next()
        .unwrap()
        .strip_prefix('/')
        .ok_or_else(denied)?
        .split('/');
    let root = segments.next().ok_or_else(denied)?;
    if !matches!(
        root,
        "suppliers"
            | "materials"
            | "units"
            | "conversions"
            | "orders"
            | "imports"
            | "settlements"
            | "maintenance"
            | "files"
    ) || !segments.all(|part| {
        !part.is_empty()
            && part
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'-' | b'_'))
    }) {
        return Err(denied());
    }
    match method {
        "GET" => Ok(Method::GET),
        "POST" if root != "files" => Ok(Method::POST),
        "PUT" if root != "files" => Ok(Method::PUT),
        _ => Err(denied()),
    }
}

async fn send(
    app: &AppState,
    runtime: &mut Runtime,
    builder: RequestBuilder,
) -> AppResult<Response> {
    let response = builder
        .timeout(Duration::from_secs(120))
        .send()
        .await
        .map_err(|_| {
            error(
                "NETWORK_FAILURE",
                "请求中断，请检查连接。重试同一提交时请保留原始内容。",
            )
        })?;
    let status = response.status();
    if status.is_success() {
        return Ok(response);
    }
    if status == StatusCode::UNAUTHORIZED {
        clear_session(runtime);
        delete_credential(&app.keyring_service);
        return Err(error("LOGIN_REQUIRED", "会话已过期，请重新登录。"));
    }
    let body: Value = response.json().await.unwrap_or_default();
    let code = body
        .pointer("/error/code")
        .and_then(Value::as_str)
        .unwrap_or("SERVICE_ERROR");
    if status == StatusCode::NOT_FOUND && matches!(code, "not_found" | "SERVICE_ERROR") {
        return Err(error(
            "CONTRACT_REQUIRED",
            "当前服务缺少采购业务接口，请检查服务版本。",
        ));
    }
    let message = body
        .pointer("/error/message")
        .and_then(Value::as_str)
        .unwrap_or("服务请求未完成，请稍后重试。");
    Err(error(code, message))
}

async fn authenticated(
    app: &AppState,
    runtime: &mut Runtime,
    method: Method,
    path: &str,
) -> AppResult<RequestBuilder> {
    let base = base_url(runtime)?;
    let credential = runtime
        .credential
        .clone()
        .ok_or_else(|| error("LOGIN_REQUIRED", "请重新登录。"))?;
    if method != Method::GET {
        // 写请求再次确认环境、实例、就绪状态和业务契约，避免升级后继续向不兼容服务提交。
        let system: SystemInfo = decode(request(app, &base, Request::System, None).await?)?;
        validate_system(&system, &app.environment)?;
        if credential.base_url != base || credential.instance_id != system.instance_id {
            clear_session(runtime);
            return Err(error("INSTANCE_CHANGED", "服务实例发生变化，请重新连接。"));
        }
        let check = app
            .client
            .get(format!("{base}/api/v1/maintenance/diagnostics"))
            .bearer_auth(&credential.token);
        let check: Value = send(app, runtime, check)
            .await?
            .json()
            .await
            .unwrap_or_default();
        if check["contract"] != "purchasing-v1" {
            return Err(error(
                "CONTRACT_REQUIRED",
                "当前服务不支持此版本的采购业务，请检查版本。",
            ));
        }
    }
    Ok(app
        .client
        .request(method, format!("{base}/api/v1{path}"))
        .bearer_auth(credential.token))
}

async fn json(app: &AppState, runtime: &mut Runtime, builder: RequestBuilder) -> AppResult<Value> {
    let response = send(app, runtime, builder).await?;
    if response.status() == StatusCode::NO_CONTENT {
        return Ok(Value::Null);
    }
    response
        .json()
        .await
        .map_err(|_| error("INVALID_RESPONSE", "响应不完整，请刷新确认操作结果。"))
}

#[tauri::command]
pub(super) async fn business_request(
    app: State<'_, AppState>,
    path: String,
    method: String,
    body: Option<Value>,
) -> AppResult<Value> {
    let method = route(&path, &method)?;
    let mut runtime = app.runtime.lock().await;
    let mut builder = authenticated(&app, &mut runtime, method, &path).await?;
    if let Some(payload) = body {
        builder = builder.json(&payload);
    }
    json(&app, &mut runtime, builder).await
}

#[tauri::command]
pub(super) async fn upload_original(
    app: State<'_, AppState>,
    request: IpcRequest<'_>,
) -> AppResult<Value> {
    let header = |name: &str| {
        request
            .headers()
            .get(name)
            .and_then(|v| v.to_str().ok())
            .ok_or_else(|| error("UPLOAD_FAILED", "缺少上传信息。"))
    };
    let command_id = header("x-command-id")?;
    let encoded = header("x-file-name")?;
    let filename = url::form_urlencoded::parse(format!("filename={encoded}").as_bytes())
        .next()
        .map(|(_, v)| v.into_owned())
        .unwrap_or_default();
    let InvokeBody::Raw(bytes) = request.body() else {
        return Err(error("UPLOAD_FAILED", "请重新选择文件。"));
    };
    if filename.is_empty() || filename.contains(['/', '\\']) || bytes.len() > 25 * 1024 * 1024 {
        return Err(error(
            "UPLOAD_FAILED",
            "文件名无效或超过桌面端的 25 MiB 限制。",
        ));
    }
    let mut runtime = app.runtime.lock().await;
    let builder = authenticated(&app, &mut runtime, Method::POST, "/files")
        .await?
        .query(&[("filename", filename)])
        .header("Content-Type", "application/octet-stream")
        .header("X-Command-ID", command_id)
        .body(bytes.clone());
    json(&app, &mut runtime, builder).await
}

fn safe_name(filename: &str) -> bool {
    let extension = filename
        .rsplit_once('.')
        .map(|(_, v)| v.to_ascii_lowercase())
        .unwrap_or_default();
    matches!(
        extension.as_str(),
        "xlsx"
            | "xls"
            | "jpg"
            | "jpeg"
            | "png"
            | "pdf"
            | "csv"
            | "tsv"
            | "txt"
            | "json"
            | "zip"
            | "gz"
    ) && !filename.starts_with('.')
        && !filename.contains(['/', '\\', ':', '*', '?', '"', '<', '>', '|'])
        && !filename.chars().any(char::is_control)
        && filename.len() <= 240
}

#[tauri::command]
pub(super) async fn download_document(
    app: State<'_, AppState>,
    handle: tauri::AppHandle,
    path: String,
    filename: String,
) -> AppResult<String> {
    let method = route(&path, "GET")?;
    if !safe_name(&filename) {
        return Err(error("INVALID_FILENAME", "请使用有效的单据或导出文件名。"));
    }
    let mut runtime = app.runtime.lock().await;
    let builder = authenticated(&app, &mut runtime, method, &path).await?;
    let mut response = send(&app, &mut runtime, builder).await?;
    drop(runtime);
    let save_error = || error("DOWNLOAD_FAILED", "无法写入下载目录，请检查空间和权限。");
    let dir = handle.path().download_dir().map_err(|_| save_error())?;
    let (stem, ext) = filename.rsplit_once('.').unwrap();
    for i in 0..1000 {
        let name = if i == 0 {
            filename.clone()
        } else {
            format!("{stem} ({i}).{ext}")
        };
        let destination = dir.join(&name);
        let mut options = fs::OpenOptions::new();
        options.write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            options.mode(0o600);
        }
        let mut output = match options.open(&destination) {
            Ok(file) => file,
            Err(e) if e.kind() == ErrorKind::AlreadyExists => continue,
            Err(_) => return Err(save_error()),
        };
        let result: AppResult<()> = async {
            while let Some(chunk) = response
                .chunk()
                .await
                .map_err(|_| error("DOWNLOAD_FAILED", "下载中断，请重试。"))?
            {
                output.write_all(&chunk).map_err(|_| save_error())?;
            }
            output.sync_all().map_err(|_| save_error())
        }
        .await;
        drop(output);
        if result.is_err() {
            let _ = fs::remove_file(&destination);
        }
        return result.map(|()| name);
    }
    Err(save_error())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_business_endpoints_and_safe_methods() {
        for path in [
            "/auth/login",
            "//example.com",
            "/orders/../login",
            "/orders/%2e%2e/auth",
            "/orders\\x",
            "/files#x",
            "/imports/\n",
        ] {
            assert!(route(path, "GET").is_err());
        }
        assert!(route("/orders/one/events", "POST").is_ok());
        assert!(route("/settlements?kind=bill&limit=50", "GET").is_ok());
        assert!(route("/files", "POST").is_err());
        assert!(route("/orders", "DELETE").is_err());
    }
    #[test]
    fn only_downloadable_names() {
        assert!(safe_name("对账单 001.PDF"));
        for name in [
            "../data.csv",
            ".hidden.pdf",
            "file.bin",
            "C:\\x.xlsx",
            "temp.xlsx.exe",
            "a.b:dest.csv",
        ] {
            assert!(!safe_name(name));
        }
    }
}
