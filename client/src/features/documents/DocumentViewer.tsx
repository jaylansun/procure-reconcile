import { useEffect, useRef, useState } from 'react';
import { Minus, Plus } from 'lucide-react';
import { Button } from '../../Controls';
import { api, useLoad } from '../../business';
import { region } from './documents';
import type { Detail, Evidence } from './documents';

function ImagePage({ job, page, selected }: { job: Detail; page: number; selected?: Evidence }) {
  const path = '/imports/' + job.id + '/pages/' + page;
  const { data, loading, error, refresh } = useLoad(() => api<{image: string}>(path), path);
  const [zoom, setZoom] = useState(100);
  const marker = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    marker.current?.scrollIntoView({ block: 'nearest', inline: 'center' });
  }, [data, selected, zoom]);
  return <>
    <div className="row">
      <Button aria-label="缩小" disabled={zoom <= 75} onClick={() => setZoom(zoom - 25)}><Minus size={13} /></Button>
      <span>{zoom}%</span><Button aria-label="放大" disabled={zoom >= 250} onClick={() => setZoom(zoom + 25)}><Plus size={13} /></Button>
      {loading && <span className="muted">载入原件…</span>}
      {error && <Button onClick={refresh}>{error} · 重试</Button>}
    </div>
    {data?.image.startsWith('data:image/jpeg;base64,') && <div className="preview-scroll">
      <div className="image-page" style={{width: zoom + '%'}}>
        <img alt={'第 ' + page + ' 页'} src={data.image} onLoad={() => marker.current?.scrollIntoView({block:'nearest',inline:'center'})} />
        {selected?.box && selected.page === page && <span ref={marker} style={region(selected.box)} />}
      </div>
    </div>}
  </>;
}

export default function DocumentViewer({ job, selected, choose }: { job: Detail; selected?: Evidence; choose: (item?: Evidence) => void }) {
  const sheets = [...new Set(job.evidence.map(e => e.sheet).filter(Boolean))];
  const [position, setPosition] = useState(String(job.pages[0]?.page ?? sheets[0] ?? ''));
  const [query, setQuery] = useState('');
  const [count, setCount] = useState(50);
  const image = job.pages.length > 0;
  useEffect(() => {
    if (selected) {
      setPosition(String(selected.page ?? selected.sheet));
      setQuery('');
    }
  }, [selected]);
  const rows = job.evidence.filter(e => String(e.page ?? e.sheet) === position &&
    [e.text,e.cell,e.id].join(' ').toLowerCase().includes(query.toLowerCase()));
  return <section className="card stack viewer">
    <div className="toolbar"><h2>来源证据</h2><span className="status">{job.evidence.length} 条</span></div>
    {(image || sheets.length > 0) && <select aria-label="页码或工作表" value={position} onChange={e => {
      choose(); setPosition(e.target.value); setCount(50);
    }}>
      {image ? job.pages.map(p => <option key={p.page} value={String(p.page)}>第 {p.page} 页 · {p.method === 'text' ? '文字' : 'OCR'}</option>)
        : sheets.map(s => <option key={s}>{s}</option>)}
    </select>}
    {image && <ImagePage key={position} job={job} page={Number(position)} selected={selected} />}
    {selected && <div className="source-detail">
      <strong>{selected.sheet ? selected.sheet + ' ! ' + selected.cell : '第 ' + selected.page + ' 页'} · {selected.id}</strong>
      <p>{selected.text || '无可用值'}</p>
      {selected.formula && <p>公式 {selected.formula}</p>}
      {selected.merged && <p>合并区域 {selected.merged}</p>}
      {selected.hidden && <p>来自隐藏区域</p>}
      {selected.warning && <p>{selected.warning}</p>}
    </div>}
    <input type="search" aria-label="搜索证据" value={query} onChange={e => { setCount(50); setQuery(e.target.value); }} placeholder="搜索原文、编号或单元格" />
    <div className="source-list">
      {rows.slice(0, count).map(e => <button type="button" aria-pressed={selected?.id === e.id} key={e.id} onClick={() => choose(e)}>
        <strong>{e.cell ?? e.id}</strong><span>{e.text || e.formula}</span></button>)}
      {rows.length > count && <Button onClick={() => setCount(count + 50)}>加载更多</Button>}
      {!rows.length && <p className="muted">无匹配证据，请下载原件核实。</p>}
    </div>
  </section>;
}
