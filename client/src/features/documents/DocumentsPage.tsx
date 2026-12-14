import { useEffect, useState } from 'react';
import { ArrowLeft, Download, Upload } from 'lucide-react';
import { acceptedFiles, allPages, api, commandId, download, upload, useLoad } from '../../business';
import { Button, Empty, Refresh, useAction } from '../../Controls';
import { statuses, working } from './documents';
import type { Detail, Job, MakeDraft } from './documents';
import ReviewPanel from './ReviewPanel';

function Task({ id, back, makeDraft }: { id: string; back: () => void; makeDraft: MakeDraft }) {
  const path = '/imports/' + id;
  const { data, loading, refresh, error } = useLoad(() => api<Detail>(path), path);
  const { busy, run, notice } = useAction();
  useEffect(() => {
    if (loading || !data || !working(data)) return;
    const timer = window.setTimeout(refresh, 2800);
    return () => clearTimeout(timer);
  }, [loading, data, refresh]);
  function change(job: Job, action: string) {
    void run(async () => {
      await api(path + '/' + action, 'POST', { command_id: commandId(), expected_version: job.version });
      await refresh();
    });
  }
  return <div className="stack">
    <div className="toolbar"><Button onClick={back}><ArrowLeft size={14} />任务列表</Button><Refresh loading={loading} refresh={refresh} /></div>
    {error && <p className="error" role="alert">{error}</p>}
    {data && <>
      <div className="card stack">
        <div className="toolbar">
          <div className="row"><h2>{data.filename}</h2><span className="status">{statuses[data.status]} · v{data.version}</span></div>
          <div className="row">
            <Button disabled={busy} onClick={() => void run(async () => {
              const filename = await download('/files/' + data.file_id + '/content', data.filename);
              return '已保存到下载目录 · ' + filename;
            })}><Download size={14} />下载原件</Button>
            {(working(data) || data.status === 'review') && <Button disabled={busy} onClick={() => change(data, 'cancel')}>取消任务</Button>}
            {['failed','cancelled'].includes(data.status) && <Button primary disabled={busy} onClick={() => change(data, 'retry')}>重新解析</Button>}
          </div>
        </div>
        {notice}
        {data.error && <p role="alert" className="error">{data.error}</p>}
        {data.document_id && <p>已关联单据 · {data.document_id}</p>}
        <details><summary>任务记录 · {data.events.length} 次</summary>{data.events.map(e => <p key={e.seq} className="muted">#{e.seq} · {new Date(e.at).toLocaleString('zh-CN')} · {statuses[e.status]} {e.error}</p>)}</details>
      </div>
      {['review','reviewed','linked'].includes(data.status) && <ReviewPanel job={data} key={data.version} refresh={refresh} makeDraft={makeDraft} />}
    </>}
  </div>;
}

function TaskList({ open }: { open: (id: string) => void }) {
  const [files, setFiles] = useState<File[]>([]);
  const [progress, setProgress] = useState('');
  const { run, notice, busy } = useAction();
  const { data, error, refresh, loading } = useLoad(() => allPages<Job>('/imports'));
  const model = useLoad(() => api<{configured:boolean;model:string | null;vision:boolean}>('/imports/model'));
  useEffect(() => {
    if (loading || !data?.some(working)) return;
    const timer = window.setTimeout(refresh, 3200);
    return () => clearTimeout(timer);
  }, [loading, data, refresh]);
  return <div className="stack">
    <section className="card stack">
      <div className="toolbar"><h2>导入原件</h2>
        <span className="status">{model.loading ? '检查模型配置…' : model.error ? '模型状态未知' : model.data?.configured ?
          (model.data.model ?? '联网模型') + (model.data.vision ? ' · 支持图像' : '') : '未配置联网模型'}</span></div>
      <p className="muted">支持 Excel、PDF、PNG、JPG 和 JPEG，单个文件最大 25 MiB。请先解密受保护文件。相同原件将复用已有任务。</p>
      {model.data?.configured && <p className="warnings">服务会将待解析内容发送至已配置的联网模型。</p>}
      <div className="row">
        <input type="file" multiple accept={acceptedFiles} aria-label="选择原件" disabled={busy}
          onChange={e => { setFiles(Array.from(e.currentTarget.files ?? [])); setProgress(''); }} />
        <Button primary disabled={busy || !files.length} onClick={() => void run(async () => {
          const jobs: Job[] = [];
          try {
            for (const file of files) {
              setProgress((jobs.length + 1) + ' / ' + files.length + ' · ' + file.name);
              const original = await upload(file);
              jobs.push(await api<Job>('/imports', 'POST', { command_id: commandId(), file_id: original.file_id }));
            }
          } finally {
            await refresh();
          }
          setProgress('');
          if (jobs.length === 1) open(jobs[0].id);
          return '已受理 ' + jobs.length + ' 份原件';
        })}><Upload size={15} />上传并解析</Button>
      </div>
      {progress && <p className="muted">{progress}</p>}
      {notice}
    </section>
    <div className="toolbar"><h2>导入任务 {data?.length}</h2><Refresh loading={loading} refresh={refresh} /></div>
    {error && <p className="error" role="alert">{error}</p>}
    {data && (data.length ? <div className="table-wrap"><table>
      <thead><tr><th>原件名称</th><th>提交时间</th><th>进度</th><th>操作</th></tr></thead>
      <tbody>{data.map(job => <tr key={job.id}>
        <td className="wrap">{job.filename}<small>{job.error}</small></td>
        <td>{new Date(job.created_at).toLocaleString('zh-CN')}</td>
        <td><span className={'status ' + (job.status === 'failed' ? 'status-warning' : job.status === 'reviewed' ? 'status-success' : '')}>{statuses[job.status]}</span></td>
        <td><Button disabled={busy} primary={job.status === 'review'} onClick={() => open(job.id)}>{job.status === 'review' ? '开始复核' : '查看任务'}</Button></td>
      </tr>)}</tbody>
    </table></div> : <Empty>尚未导入原件</Empty>)}
  </div>;
}

export default function Documents({ makeDraft }: { makeDraft: MakeDraft }) {
  const [id, setId] = useState('');
  return id ? <Task id={id} back={() => setId('')} makeDraft={makeDraft} /> : <TaskList open={setId} />;
}
