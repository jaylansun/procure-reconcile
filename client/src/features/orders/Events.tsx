import { useState } from 'react';
import { acceptedFiles, api, download, localDate, upload } from '../../business';
import { Button, useAction } from '../../Controls';
import { eventNames, eventCommand, isPositive, lineText, priceText } from './orders';
import type { Order, OrderLine, EntryEvent } from './orders';

export function Lines({ lines }: { lines: OrderLine[] }) {
  return <div className="table-wrap"><table className="line-table">
    <thead><tr>{['物料 / 单位','原约定 → 现约定','未税 / 税额','含税金额','应交','累计到货','净接受'].map(name => <th key={name}>{name}</th>)}</tr></thead>
    <tbody>{lines.map(r => <tr key={r.id}>
      <td>{lineText(r)} / {r.unit_name}<small>{priceText(r)}</small></td>
      <td>{r.original_quantity} → {r.quantity}<small>减量 {r.reduced}</small></td>
      <td>{r.net} / {r.tax}</td><td>{r.gross}</td>
      <td>{r.due}<small>待补 {r.replacement_due}</small></td>
      <td>{r.arrived}<small>普通可收 {r.open_quantity}</small></td>
      <td>{r.accepted}<small>问题 {r.pending} · 超收 {r.excess}</small></td>
    </tr>)}</tbody>
  </table></div>;
}

export function History({ order }: { order: Order }) {
  const { notice, run, busy } = useAction();
  const label = (id: string) => 'v' + order.events.find(e => e.id === id)?.version;
  return <section className="card stack">
    <h2>版本与履约记录</h2>{notice}
    {[...order.events].reverse().map(event => {
      const { action, details } = event;
      const fileId = details.file_id;
      return <div key={event.id} className="event stack">
        <div className="row">
          <span className="status">v{event.version}</span><strong>{eventNames[action] ?? action}</strong>
          {event.quantity} {event.reversed && <span className="status status-warning">已冲销</span>}
          {isPositive(event.remaining) && <span className="status status-warning">{action === 'return' ? '待补 ' : '待退 '}{event.remaining}</span>}
          {details.category && ({ problem: '问题货', accepted: '已接受', excess: '超收' } as Record<string,string>)[details.category]}
          {details.obligation === 'replace' ? '补交' : details.obligation === 'reduce' ? '减量' : ''}
          {event.receipt_id && <span>批次 {event.receipt_id.slice(0, 8)}</span>}
          {event.related_id && <span>关联 {label(event.related_id)}</span>}
          {event.corrects_id && <span>更正 {label(event.corrects_id)}</span>}
          <span className="muted">{event.business_date}</span>
          {fileId && <Button disabled={busy} onClick={() => void run(async () => {
            const file = await api<{original_name:string}>('/files/' + fileId);
            return '已保存到下载目录 · ' + await download('/files/' + fileId + '/content', file.original_name);
          })}>下载附件</Button>}
        </div>
        {event.reason && <p className="muted">{event.reason}</p>}
        {details.lines && <details><summary>{String(details.order_no)} · {String(details.supplier_name)} · 查看本版约定</summary>
          <Lines lines={details.lines} /></details>}
      </div>;
    })}
  </section>;
}

export function Fulfilment({ order, onSave, initial }: { order: Order; onSave: (order: Order) => void; initial: string }) {
  const [action, setAction] = useState(initial);
  const [lineId, setLineId] = useState(order.lines[0].id);
  const [receipt, setReceipt] = useState(order.receipts.find(r => !r.reversed)?.id ?? '');
  const [category, setCategory] = useState('problem');
  const { run, notice, busy, reset } = useAction();
  const receiving = action === 'receive';
  const returning = action === 'return';
  const undo = action === 'reverse' || action === 'cancel';
  const lineName = (id: string) => {
    const line = order.lines.find(l => l.id === id)!;
    return lineText(line) + ' / ' + line.unit_name + ' · ' + id.slice(0, 6);
  };
  const isPlan = (e: EntryEvent) => ['exchange', 'plan_return'].includes(e.action) && isPositive(e.remaining);
  const options = (events: EntryEvent[], hint: string) => <>
    <option value="">{hint}</option>
    {events.map(e => <option key={e.id} value={e.id}>v{e.version} · {e.business_date} · {eventNames[e.action]} {e.quantity}
      {e.receipt_id && ' · 批次 ' + e.receipt_id.slice(0, 8)}{isPositive(e.remaining) && ' · 剩余 ' + e.remaining}</option>)}
  </>;
  const corrections = order.events.filter(e => e.action === action && e.reversed && !order.events.some(other => other.corrects_id === e.id));
  const plans = order.events.filter(e => isPlan(e) && e.receipt_id === receipt);
  const replacements = order.events.filter(e => e.action === 'return' && !e.reversed && e.order_line_id === lineId && isPositive(e.remaining));
  return <>
    {order.receipts.length > 0 && <section className="stack">
      <h2>收货批次</h2>
      <div className="table-wrap"><table>
        <thead><tr>{['批次 / 日期','订单行','到货','初始接受','初始问题','净接受','待处理','已约定','超收'].map(v => <th key={v}>{v}</th>)}</tr></thead>
        <tbody>{order.receipts.map(r => <tr key={r.id} className={r.reversed ? 'muted' : ''}>
          <td title={r.id}>{r.id.slice(0, 8)} {r.reversed && '已冲销'}<small>{r.business_date}</small></td>
          <td>{lineName(r.order_line_id)}</td>
          <td>{r.arrived}</td><td>{r.initial_accepted}</td><td>{r.initial_problem}</td><td>{r.accepted}</td>
          <td>{r.pending}</td><td>{r.reserved}</td><td>{r.excess}</td>
        </tr>)}</tbody>
      </table></div>
    </section>}
    <section className="card stack">
      <div className="tabs">{['receive','accept','exchange','plan_return','return','cancel','reverse'].map(key =>
        <button key={key} disabled={busy} aria-pressed={action === key} onClick={() => { setAction(key); reset(); }}>{eventNames[key]}</button>)}</div>
      <form className="stack" key={action} onSubmit={e => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        void run(async () => {
          const file = form.get('file');
          const attachment = file instanceof File && file.size ? await upload(file) : null;
          const saved = await api<Order>('/orders/' + order.id + '/events', 'POST', eventCommand(form, action, order, attachment?.file_id));
          onSave(saved);
        });
      }}>
        <p className="muted">{receiving ? '到货量等于接受量加问题量。超收部分计入问题量，退货补交请选对应事项。'
          : returning ? '按来源分别登记。需补交的退货将生成待补事项，未纳入订单的超收退回不影响应交量。'
          : undo ? '取消仅释放剩余约定。冲销保留历史记录，可在收货或退货时选择冲销记录重录。'
          : '问题量包含已约定和超收数量。超收需追加订单变更纳入后才能接受。约定退换货后仍需登记实际退货。'}</p>
        <div className="grid">
          <label>业务日期<input required name="business_date" type="date" defaultValue={localDate()} /></label>
          {receiving ? <>
            <label>订单行<select name="order_line_id" value={lineId} onChange={e => setLineId(e.target.value)}>
              {order.lines.map(l => <option key={l.id} value={l.id}>{lineName(l.id)}</option>)}</select></label>
            <label>收货性质<select name="replacement_id" key={lineId}>{options(replacements, '普通到货')}</select></label>
            <label>到货量<input name="arrived" inputMode="decimal" required /></label>
            <label>接受量<input name="accepted" inputMode="decimal" required /></label>
            <label>问题量（含超收）<input name="problem" inputMode="decimal" required defaultValue="0" /></label>
          </> : undo ? <label>原始记录<select name="event_id" required>
            {options(order.events.filter(e => action === 'cancel' ? isPlan(e) : ['receive','return','accept'].includes(e.action) && !e.reversed), '请选择原始记录')}
          </select></label> : <>
            <label>收货来源<select name="receipt_id" required value={receipt} onChange={e => setReceipt(e.target.value)}>
              <option value="">请选择批次</option>
              {order.receipts.filter(r => !r.reversed).map(r => <option key={r.id} value={r.id}>{r.id.slice(0, 8)} · {lineName(r.order_line_id)}</option>)}
            </select></label>
            <label>数量<input name="quantity" inputMode="decimal" required /></label>
            {returning && <>
              <label>退货类别<select name="category" value={category} onChange={e => setCategory(e.target.value)}>
                <option value="problem">问题货</option><option value="accepted">已接受货</option><option value="excess">未纳入的超收</option></select></label>
              {category !== 'excess' && <label>交货义务<select required name="obligation">
                <option value="">请选择</option><option value="replace">补交</option><option value="reduce">减少应交量</option></select></label>}
              {category === 'problem' && <label>关联退换约定<select name="event_id" key={receipt}>{options(plans, '直接退回未约定部分')}</select></label>}
            </>}
          </>}
          {(receiving || returning) && <>
            {corrections.length > 0 && <label>更正重录<select name="corrects_id">{options(corrections, '本次为新增')}</select></label>}
            <label>附件（可选）<input type="file" name="file" accept={acceptedFiles} /></label>
          </>}
          <label>{receiving ? '备注（可选）' : '原因'}<input name="reason" maxLength={1000} required={!receiving} /></label>
        </div>
        {notice}
        <div className="row"><Button primary type="submit" disabled={busy}>提交 · {eventNames[action]}</Button></div>
      </form>
    </section>
  </>;
}
