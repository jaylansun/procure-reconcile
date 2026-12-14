# Jenkins构建与OrbStack发布

采购项目使用共享Jenkins中的独立任务`procure-reconcile`，源码固定为`https://github.com/jaylansun/procure-reconcile.git`的可信`main`，脚本入口为根`Jenkinsfile`。不配置PR发布或自动触发；日常点击“立即构建”。DevPilot任务及业务资源不修改。

## 操作入口

- Jenkins：`http://127.0.0.1:8080/job/procure-reconcile/`。
- 正式API使用`https://sunjialedeMacBook-Pro.local:18443`。
- 2026 年 11 月 17 日记录的 IP 备用入口为`https://192.168.1.100:18443`，地址以实际网卡状态为准。
- 本机诊断API：`http://127.0.0.1:18080`。
- 管理员资料：本机忽略提交的`.local/production-admin.txt`，正式账号由用户指定，密码仅保存在本机私有记录及独立部署凭据中，不作为源码中的默认密码。
- 独立部署配置：本机`.local/deploy.env`及Jenkins Secret file `procure-deploy-env`。首次初始化和认证冒烟需要独立bootstrap字段，已有管理员不会被覆盖；修改密码后需同步该凭据供发布验证。

客户端使用HTTPS地址。在其他Mac/Windows设备上需要信任`.local/tls/ca.crt`所表示的本项目根证书；只分发这个公开证书，不分发`ca.key`或`server.key`。桌面网络层采用系统根证书，信任导入后重启桌面客户端再连接。2026-11-03经用户明确授权，已在当前Mac用户的登录钥匙串导入根CA并配置SSL信任；系统证书校验和无需指定CA的HTTPS访问均通过。其他设备仍需分别安装信任。2026-11-03已将绑定更新为192.168.1.42，并沿用原根CA重签服务器证书；已信任原CA的设备无需重新导入证书，在桌面端设置中更新服务地址即可。地址变化后需重新签发匹配SAN的服务证书并更新配置，不能关闭证书验证。

## 稳定访问与端口探针

2026年11月17日按当前Mac地址修复服务器证书和网关入口。`PROCURE_LAN_BIND=0.0.0.0`表示HTTPS网关监听所有IPv4接口，`PROCURE_SERVER_HOST=sunjialedeMacBook-Pro.local`用于客户端连接和TLS主机名校验。服务器证书同时包含当前IP和本机主机名。API发布到本机回环18080，PostgreSQL使用内部网络。

`PROCURE_SERVER_HOST`为可选项，旧配置省略时使用`PROCURE_LAN_BIND`校验证书。采用通配监听地址时，需要显式填写可验证的服务主机名。该变量填写纯主机名或IP，客户端连接地址另包含`https://`和18443端口。

候选阶段使用同一根CA和服务主机名，分别验证容器内部`gateway:443`与`host.docker.internal:18443`的TLS、存活和维护状态，宿主端口连接失败会中止发布并保留维护状态。其他Mac和Windows设备需要分别验证主机名解析及CA信任，解析未就绪时可使用当前IP备用入口。

## 每次构建

1. 检出可信main，记录完整提交SHA。标签为`<40位SHA>-<Jenkins构建号>`。
2. 在容器里检查uv锁、Ruff、全部后端测试（真实隔离PG，不允许跳过），以及客户端类型、React构建和组件测试。该阶段不加载正式部署秘密。
3. 构建`procure-api`、`procure-ops`、`procure-db`、`procure-gateway`四个镜像，记录SHA标签、源码revision及镜像ID。ops仅用于维护，不给业务API挂Docker socket。
4. 注入本项目Secret file，启动一次性维护容器。跨任务目标flock和持久journal阻止重叠发布及无条件重试。
5. 持久启用维护，停止并排空API，PG保持运行。逻辑dump与附件tar/逐文件SHA256配套保存，恢复到独立临时PG验证后才迁移。
6. 待发布镜像显式执行一次Alembic。首次受控初始化管理员，已有账号必须匹配且不覆盖；候选验证schema、文件原子读写、维护中的HTTP状态及经CA/主机名校验的网关HTTPS。
7. 开放后验证登录、会话、工作台、业务契约、订单、对账单、发票、导入任务列表和退出。只读探针不会生成演示单据。全部通过才记录成功，失败保留现场，不自动覆盖数据库。

首次初始化由Jenkins Secret file经stdin提供，只给短生命周期维护命令；不扩展普通CLI的明文参数，也不把bootstrap密码注入长期API。日常管理员CLI仍采用交互隐藏输入。

## 资源及秘密边界

| 资源 | 名称或位置 |
| --- | --- |
| 正式容器 | `procure-db-1`、`procure-api-1`、`procure-gateway-1` |
| 正式网络 | `procure_default` |
| 数据库卷 | `procure_postgres`，PG不发布宿主端口 |
| 原件与维护门禁卷 | `procure_files`，API/ops同UID10001 |
| 配套备份 | `procure_backups` |
| 发布锁和journal | `procure_release_state` |
| TLS证书 | `procure_tls`；Caddy只读挂载 |
| CI临时资源 | `procure-ci-<构建号>`，无宿主端口、tmpfs PG，无正式凭据 |
| 恢复验证资源 | `procure-restore-<构建号>`前缀，独立网络/卷/随机密码，结束只清理该组 |

Jenkins工作目录在容器中，因此不把该路径当作Mac宿主bind源。PG初始化脚本和网关配置进入专属镜像；秘密用Secret file、stdin及独立命名卷提供。归档只有脱敏JUnit、源码/镜像标识和发布JSONL，不归档私有env、TLS私钥、完整inspect或展开的Compose。

`procure_files`由维护容器首次挂载初始化，`procure_tls`由受控证书准备步骤预置，正式Compose将它们作为外部命名卷。日常不重建PG，不执行`down -v`或全局prune。

## 失败排查

Jenkins构建页查看阶段和`.local/release-reports/release-<构建号>.jsonl`归档。发布状态保存在独立卷`/state/current.json`与历史记录，`procure-ops:<标签> --resume-inspect`仅只读查看，不自动解除维护或恢复数据库。

未完成的发布再次运行会拒绝自动接续。操作人员须先核对失败阶段、镜像、实际schema、备份哈希和是否已有新写入，再选择向前修复；不能直接删除journal、取消维护标记或恢复旧备份来伪装成功。

API 的命令、原件、导入任务和 LangGraph 检查点共用维护门禁。部署维护时停止新任务领取并排空在途写入。控制器检查迁移、适配器版本及业务契约，恢复校验包括业务和检查点表。新镜像中含中英文 Tesseract 资源，首次构建需要能访问 Debian 软件源。

## 业务配置与客户端交付

默认禁用联网模型。只有在已经确认供应商、预算和数据发送范围后，才在采购项目专属 Secret file 中提供 `PROCURE_MODEL_ENDPOINT`、`PROCURE_MODEL_NAME`、`PROCURE_MODEL_KEY` 和 `PROCURE_MODEL_VISION`。参见[模型配置](../model-evaluation.md)。不在 Jenkinsfile、GitHub Actions、桌面程序、普通日志或示例文件中填写密钥。

服务流水线构建 React 并运行测试。Mac 安装包由 macOS 单独构建，Windows x64 由仓库的 Windows desktop 工作流构建。安装包与服务需分别验收。正式客户端连接本机 OrbStack 的 HTTPS 服务，首次未预填时到「连接设置」填写地址。其他局域网设备还需核对证书和主机名。18082 仅用于本机验收，不参与正式部署。

实际构建号、通过范围和发布结果以执行日志及Jenkins记录为准。

首个验收基线：Jenkins构建#1 SUCCESS（281秒），源码aeb4994b0cfa488bd08ad761ede075add82a19b4，后端469项和前端2项通过；schema为0003_infrastructure。最新状态以Jenkins构建页及归档发布记录为准。
