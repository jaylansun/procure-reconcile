import { invoke } from '@tauri-apps/api/core';
import { useCallback, useEffect, useRef, useState } from 'react';
import { describeError } from './native';

export const commandId = () => crypto.randomUUID();
export const localDate = (date = new Date()) =>
  [date.getFullYear(), date.getMonth() + 1, date.getDate()].map(n => String(n).padStart(2, '0')).join('-');

export type Upload = { file_id: string; original_name: string; sha256: string; size_bytes: number; media_type: string };
export const acceptedFiles = '.xls,.xlsx,.pdf,.jpg,.jpeg,.png';

function serviceError(reason: unknown) {
  const { code, message } = describeError(reason);
  if (['LOGIN_REQUIRED', 'INSTANCE_CHANGED', 'ENVIRONMENT_MISMATCH', 'API_VERSION_MISMATCH'].includes(code)) {
    window.dispatchEvent(new CustomEvent('session-lost', { detail: { code, message } }));
  }
  const hint = code.includes('version') || code.includes('stale') ? ' 请刷新后核对最新版本。' : '';
  return Object.assign(new Error(message + hint), { code });
}

// 网络中断时，重试相同内容仍沿用原命令号。只在当前会话内存保留少量未确认请求。
const uncertain = new Map<string, string>();
export const resetRetries = () => uncertain.clear();

export async function api<T>(path: string, method: 'GET' | 'POST' | 'PUT' = 'GET', body?: unknown): Promise<T> {
  const data = body && typeof body === 'object' && 'command_id' in body && typeof body.command_id === 'string'
    ? { ...body, command_id: body.command_id } : null;
  const key = data ? JSON.stringify([path, method, { ...data, command_id: undefined }]) : '';
  if (data) data.command_id = uncertain.get(key) ?? data.command_id;
  try {
    const result = await invoke<T>('business_request', { path, method, body: data ?? body ?? null });
    uncertain.delete(key);
    return result;
  } catch (reason) {
    const error = serviceError(reason);
    if (data && ['NETWORK_FAILURE', 'INVALID_RESPONSE', 'CONNECTION_TIMEOUT'].includes(error.code)) {
      if (uncertain.size >= 50) uncertain.delete(uncertain.keys().next().value!);
      uncertain.set(key, data.command_id);
    }
    throw error;
  }
}

export async function allPages<T>(path: string): Promise<T[]> {
  const rows: T[] = [];
  const separator = path.includes('?') ? '&' : '?';
  for (;;) {
    const { items } = await api<{ items: T[] }>(path + separator + 'limit=100&offset=' + rows.length);
    if (!Array.isArray(items)) throw new Error('服务返回的列表格式不兼容。');
    rows.push(...items);
    if (items.length < 100) return rows;
  }
}

const pendingUploads = new WeakMap<File, string>();
export async function upload(file: File): Promise<Upload> {
  if (!file.size || file.size > 25 * 1024 * 1024) throw new Error('请选择非空且不超过 25 MiB 的文件。');
  const id = pendingUploads.get(file) ?? commandId();
  pendingUploads.set(file, id);
  try {
    const result = await invoke<Upload>('upload_original', await file.arrayBuffer(), {
      headers: { 'x-command-id': id, 'x-file-name': encodeURIComponent(file.name) },
    });
    pendingUploads.delete(file);
    return result;
  } catch (reason) { throw serviceError(reason); }
}

// 原件名可以超过本机安全文件名长度，下载时回退到不可变文件标识并保留后缀。
export function downloadName(path: string, filename: string) {
  const source = path.match(/^\/files\/([0-9a-f-]+)\/content$/i);
  const suffix = filename.match(/\.(xlsx?|pdf|png|jpe?g)$/i);
  const unsafe = /^[.]|[\\/:*?"<>|]|^(con|nul|aux|prn|com[0-9]|lpt[0-9])\./i.test(filename)
    || new TextEncoder().encode(filename).length > 240;
  return source && suffix && unsafe ? source[1] + suffix[0] : filename;
}

export async function download(path: string, filename: string) {
  try {
    return await invoke<string>('download_document', { path, filename: downloadName(path, filename) });
  } catch (reason) { throw serviceError(reason); }
}

// 丢弃较慢请求的迟到响应。刷新期间保留已加载内容，防止清空正在编辑的字段。
export function useLoad<T>(loader: () => Promise<T>, key = '') {
  const [data, setData] = useState<T>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const latest = useRef(loader);
  latest.current = loader;
  const refresh = useCallback(async () => {
    const id = ++seq.current;
    setLoading(true);
    try {
      const next = await latest.current();
      if (id === seq.current) { setData(next); setError(''); }
    } catch (e) {
      if (id === seq.current) setError(describeError(e).message);
    } finally {
      if (id === seq.current) setLoading(false);
    }
  }, []);
  useEffect(() => {
    setData(undefined);
    void refresh();
    return () => { ++seq.current; };
  }, [key, refresh]);
  return { data, refresh, loading, error };
}
