import { useEffect, useRef } from 'react';
import { X } from 'lucide-react';
import { api, useLoad } from '../../business';
import { Button, Refresh } from '../../Controls';
import ReviewPanel from '../documents/ReviewPanel';
import type { Detail } from '../documents/documents';
import { Lines, History } from '../orders/Events';
import type { Order } from '../orders/orders';
import type { Source } from './settlements';

export type Lookup = { type: 'order'; source: Source } | { type: 'import'; id: string };

function OrderSource({ source }: { source: Source }) {
  const { data, error, loading, refresh } = useLoad(() => api<Order>('/orders/' + source.order_id));
  const receipt = data?.receipts.find(r => r.id === source.receipt_id);
  return <div className="stack">
    <div className="toolbar"><h2>{source.order_no} · 批次 {source.receipt_id.slice(0, 8)}</h2><Refresh loading={loading} refresh={refresh} /></div>
    <p className="inset">核对依据 · {source.business_date} · {source.basis === 'tax_inclusive' ? '含税' : '未税'} ¥{source.unit_price} / {source.unit_name} · 税率 {source.tax_percent}%</p>
    {error && <p className="error">{error}</p>}
    {data && <>
      <h2>当前订单 · v{data.version} · {data.supplier_name}</h2>
      {receipt && <p>本批到货 {receipt.arrived}　初始接受 {receipt.initial_accepted}　初始问题 {receipt.initial_problem}　当前净接受 {receipt.accepted}　待处理 {receipt.pending} {receipt.reversed && '· 已冲销'}</p>}
      <Lines lines={data.lines} />
      <History order={data} />
    </>}
  </div>;
}

function ImportSource({ id }: { id: string }) {
  const { data, error, loading, refresh } = useLoad(() => api<Detail>('/imports/' + id));
  return <div className="stack">
    <div className="toolbar"><h2>{data?.filename}</h2><Refresh loading={loading} refresh={refresh} /></div>
    {error && <p className="error">{error}</p>}
    {data && (data.status === 'linked' ? <ReviewPanel job={data} refresh={refresh} /> :
      <p className="error">该任务尚未关联单据，请检查原件。</p>)}
  </div>;
}

// 原位查阅来源，保留底层尚未提交的分配和差异说明。
export default function SourceDialog({ lookup, close }: {lookup: Lookup; close: () => void}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const active = dialog.current!;
    active.showModal();
    return () => active.close();
  }, []);
  return <dialog ref={dialog} className="source-dialog" aria-label="核对来源" onCancel={close}>
    <div className="toolbar"><strong>{lookup.type === 'order' ? '订单与收货历史' : '原件与字段复核记录'}</strong>
      <Button onClick={close}><X size={14} />返回核对</Button></div>
    {lookup.type === 'order' ? <OrderSource source={lookup.source} /> : <ImportSource id={lookup.id} />}
  </dialog>;
}
