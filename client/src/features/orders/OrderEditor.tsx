import { useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { api, commandId, localDate } from '../../business';
import { Button, useAction } from '../../Controls';
import { EntrySelect } from '../catalog/EntrySelect';
import type { CatalogData } from '../catalog/catalog';
import { lineDraft } from './orders';
import type { Order, LineDraft } from './orders';

export default function OrderEditor({ original, catalog, onSave, close }: {
  original: Order | null; catalog: CatalogData; onSave: (saved: Order) => void; close: () => void;
}) {
  const { notice, busy, run } = useAction();
  const active = original?.status === 'active';
  const [supplier, setSupplier] = useState(original?.supplier_id ?? '');
  const [lines, setLines] = useState<LineDraft[]>(() => original ? original.lines.map(lineDraft) : [lineDraft()]);
  function setLine(index: number, change: Partial<LineDraft>) {
    setLines(lines.map((line, i) => i === index ? { ...line, ...change } : line));
  }
  return <form className="card stack" onSubmit={e => {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    void run(async () => {
      const result = await api<Order>(original ? '/orders/' + original.id : '/orders', original ? 'PUT' : 'POST', {
        command_id: commandId(), supplier_id: supplier, order_no: String(fields.get('number')).trim() || undefined,
        business_date: fields.get('date'), lines,
        ...(original && { expected_version: original.version, reason: fields.get('reason') || undefined }),
      });
      onSave(result);
    });
  }}>
    <div className="toolbar"><h2>{active ? '追加订单变更' : original ? '编辑草稿' : '新建采购订单'}</h2>
      <Button onClick={close} disabled={busy}>取消</Button></div>
    <div className="grid">
      <EntrySelect label="供应商" entries={catalog.suppliers} value={supplier} onChange={setSupplier} disabled={active} />
      <label>订单号<input name="number" maxLength={80} defaultValue={original?.order_no} readOnly={active} placeholder="留空自动生成" /></label>
      <label>业务日期<input name="date" type="date" required readOnly={active} defaultValue={original?.business_date ?? localDate()} /></label>
    </div>
    {active && <p className="muted">数量填写变更后的约定总量。退货减量另计，既有收货保留原价。</p>}
    {lines.map((line, i) => <section key={i} className="inset stack">
      <div className="toolbar"><h3>明细 {i + 1}</h3>
        {lines.length > 1 && !active && <Button onClick={() => setLines(lines.filter((_, j) => i !== j))}><Trash2 size={14} />移除</Button>}</div>
      <div className="grid">
        <EntrySelect label="物料与规格" entries={catalog.materials} value={line.material_id} onChange={id => setLine(i, { material_id: id })} disabled={active} />
        <EntrySelect label="单位" entries={catalog.units} value={line.unit_id} onChange={id => setLine(i, { unit_id: id })} disabled={active} />
        <label>数量<input required inputMode="decimal" value={line.quantity} onChange={e => setLine(i, { quantity: e.target.value })} /></label>
        <label>计价方式<select value={line.basis} onChange={e => setLine(i, { basis: e.target.value as LineDraft['basis'] })}>
          <option value="tax_inclusive">含税单价</option><option value="tax_exclusive">未税单价</option></select></label>
        <label>单价（元）<input required inputMode="decimal" value={line.unit_price} onChange={e => setLine(i, { unit_price: e.target.value })} /></label>
        <label>税率（%）<input required inputMode="decimal" value={line.tax_percent} onChange={e => setLine(i, { tax_percent: e.target.value })} /></label>
      </div>
    </section>)}
    {active && <label>变更原因<input name="reason" required maxLength={1000} /></label>}
    {notice}
    <div className="toolbar">
      {!active && <Button onClick={() => setLines([...lines, lineDraft()])}><Plus size={14} />添加明细</Button>}
      <Button primary type="submit" disabled={busy}>{active ? '提交变更' : '保存草稿'}</Button>
    </div>
  </form>;
}
