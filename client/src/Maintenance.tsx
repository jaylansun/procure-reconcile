import { useState } from 'react';
import { Archive, FileDown } from 'lucide-react';
import { download, api, localDate, useLoad } from './business';
import { Button, Refresh, useAction } from './Controls';
import { statuses } from './features/documents/documents';
import type { Status } from './features/documents/documents';

type Diagnostics = {
  contract: string; schema: string[]; jobs: Record<string, number>; checkpoint_versions: number[];
  environment: string; postgres_major: number; api_version: string;
};

export default function Maintenance() {
  const { loading, error, refresh, data } = useLoad(() => api<Diagnostics>('/maintenance/diagnostics'));
  const { run, notice, busy } = useAction();
  const [confirming, setConfirming] = useState(false);
  function save(backup: boolean) {
    void run(async () => {
      const filename = await download(backup ? '/maintenance/backup' : '/maintenance/diagnostics-file',
        'procure-' + (backup ? 'backup-' : 'diagnostics-') + localDate() + (backup ? '.zip' : '.json'));
      setConfirming(false);
      return '已保存到下载目录 · ' + filename + (backup ? '。压缩包包含敏感业务数据及原件，请妥善保管。' : '');
    });
  }
  return <section className="card stack">
    <div className="toolbar"><h2>维护与备份</h2><Refresh loading={loading} refresh={refresh} /></div>
    {error && <p className="error" role="alert">{error}</p>}
    {data && <>
      <div className="grid">
        <div><small>业务兼容性</small><p>API v{data.api_version} · {data.contract}</p></div>
        <div><small>数据库</small><p>PostgreSQL {data.postgres_major} · {data.schema.join(' / ')}</p></div>
        <div><small>工作流检查点版本</small><p>{data.checkpoint_versions.join('、') || '暂无'}</p></div>
      </div>
      {data.contract !== 'purchasing-v1' && <p className="error">业务版本不兼容，请更新客户端或服务。</p>}
      {Object.keys(data.jobs).length > 0 && <div className="row">
        <span className="muted">导入任务</span>
        {Object.entries(data.jobs).map(([key,count]) => <span key={key} className="status">{statuses[key as Status] ?? key} {count}</span>)}
      </div>}
      <div className="row">
        <Button onClick={() => save(false)} disabled={busy}><FileDown size={14} />导出脱敏诊断</Button>
        <Button onClick={() => setConfirming(true)} disabled={busy || confirming}><Archive size={14} />备份数据库与附件</Button>
      </div>
      {confirming && <div className="inset stack">
        <p>将从{data.environment === 'production' ? '正式' : '开发'}环境导出备份至本机下载目录。压缩包包含敏感业务数据及原件，请妥善保管。</p>
        <div className="row"><Button primary disabled={busy} onClick={() => save(true)}>确认下载备份</Button>
          <Button disabled={busy} onClick={() => setConfirming(false)}>取消</Button></div>
      </div>}
      {notice}
    </>}
  </section>;
}
