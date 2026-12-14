import { useState } from 'react';
import { MapPin, Plus } from 'lucide-react';
import { api, commandId } from '../../business';
import { Button, useAction } from '../../Controls';
import DocumentViewer from './DocumentViewer';
import type { Detail, Evidence, Fields, MakeDraft } from './documents';

const headerLabels = { supplier: '供应商', number: '单据编号', document_date: '单据日期' };
const labels = { material: '物料', unit: '单位', quantity: '数量', unit_price: '单价', tax_percent: '税率（%）', gross: '含税金额' };
const keys = Object.keys(labels) as (keyof typeof labels)[];

function Snapshot({ fields }: { fields: Fields }) {
  return <div className="stack">
    <p>{[fields.supplier, fields.number, fields.document_date].filter(Boolean).join(' · ')}</p>
    <div className="table-wrap"><table><thead><tr>{keys.map(key => <th key={key}>{labels[key]}</th>)}</tr></thead>
      <tbody>{fields.lines.map((line, i) => <tr key={i}>{keys.map(key => <td key={key}>{line[key] || '—'}</td>)}</tr>)}</tbody></table></div>
  </div>;
}

export default function ReviewPanel({ job, refresh, makeDraft }: { job: Detail; refresh: () => Promise<void>; makeDraft?: MakeDraft }) {
  const original = job.reviewed ?? job.candidate;
  const [fields, setFields] = useState<Fields>(original);
  const [selected, choose] = useState<Evidence>();
  const { run, busy, notice } = useAction();
  const editable = ['review','reviewed'].includes(job.status);
  const dirty = JSON.stringify(fields) !== JSON.stringify(original);
  const evidence = new Map(job.evidence.map(item => [item.id, item]));

  function sources(ids: string[] = [], index?: number) {
    const amend = (next: string[]) => {
      if (index === undefined) setFields({ ...fields, evidence_ids: next });
      else setFields({ ...fields, lines: fields.lines.map((line, i) => i === index ? { ...line, evidence_ids: next } : line) });
    };
    return <div className="row">
      {ids.map(id => <span className="row" key={id}>
        <button type="button" className="text-button" title={evidence.get(id)?.text} onClick={() => choose(evidence.get(id))}>
          <MapPin size={13} />{evidence.get(id)?.cell ?? id}</button>
        {editable && <button type="button" aria-label={'解除引用 ' + id} className="text-button" onClick={() => amend(ids.filter(x => x !== id))}>×</button>}
      </span>)}
      {!ids.length && <small className="muted">无证据引用</small>}
      {editable && selected && !ids.includes(selected.id) && <Button onClick={() => amend([...ids, selected.id])}>引用 {selected.id}</Button>}
    </div>;
  }

  return <div className="stack">
    <div className="review-grid">
      <DocumentViewer job={job} selected={selected} choose={choose} />
      <form className="card stack" onSubmit={e => {
        e.preventDefault();
        void run(async () => {
          await api('/imports/' + job.id + '/review', 'POST', {
            command_id: commandId(), expected_version: job.version, data: fields,
          });
          await refresh();
          window.scrollTo(0, 0);
        });
      }}>
        <div className="toolbar"><h2>字段复核</h2><span className="status">{job.provider || '人工补录'}</span></div>
        <p className="muted">点击证据编号定位原文。核实后可生成草稿，账单和发票仍需另行确认。</p>
        {job.issues.length > 0 && <div className="warnings">{job.issues.map((issue,i) => <p key={i}>{issue}</p>)}</div>}
        {makeDraft && job.status === 'reviewed' && !dirty && <div className="row">
          <Button primary disabled={busy} onClick={() => makeDraft('bill',{ id: job.id,version: job.version,fields })}>转为账单草稿</Button>
          <Button disabled={busy} onClick={() => makeDraft('invoice',{ id: job.id,version: job.version,fields })}>转为发票草稿</Button>
        </div>}
        <div className="grid">
          {(Object.keys(headerLabels) as (keyof typeof headerLabels)[]).map(key => <label key={key}>{headerLabels[key]}
            <input readOnly={!editable} value={fields[key] ?? ''} onChange={e => setFields({ ...fields, [key]: e.target.value })} />
          </label>)}
        </div>
        {sources(fields.evidence_ids)}
        {fields.lines.map((line,index) => <section className="inset stack" key={index}>
          <div className="toolbar"><h3>明细 {index + 1}</h3>
            {editable && <Button onClick={() => setFields({ ...fields, lines: fields.lines.filter((_,i) => i !== index) })}>移除</Button>}
          </div>
          <div className="grid">{keys.map(key => <label key={key}>{labels[key]}
            <input readOnly={!editable} value={line[key] ?? ''} onChange={e => setFields({ ...fields,
              lines: fields.lines.map((item,i) => i === index ? { ...line, [key]: e.target.value } : item) })} />
          </label>)}</div>
          {sources(line.evidence_ids, index)}
        </section>)}
        {notice}
        {editable && <div className="toolbar">
          <Button onClick={() => setFields({ ...fields, lines: [...fields.lines, {}] })}><Plus size={14} />添加明细</Button>
          <Button type="submit" primary disabled={!fields.lines.length || busy || (job.status === 'reviewed' && !dirty)}>确认字段</Button>
        </div>}
      </form>
    </div>
    <section className="card stack">
      <h2>候选与人工修订</h2>
      <details><summary>原始候选</summary><Snapshot fields={job.candidate} /></details>
      {job.history.map(record => record.fields && <details key={record.version}>
        <summary>人工复核 · v{record.version}</summary><Snapshot fields={record.fields} /></details>)}
    </section>
  </div>;
}
