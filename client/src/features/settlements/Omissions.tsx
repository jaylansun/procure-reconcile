import { useState } from 'react';
import { Button, Refresh, useAction } from '../../Controls';
import { api, commandId, useLoad } from '../../business';
import type { Kind } from './settlements';

type Balance = {
  id: string; supplier_name: string; order_no: string; version: number; material_name: string;
  specification?: string; unit_name: string; available: string; business_date: string;
};

export default function Omissions({ kind, onSaved }: { kind: Kind; onSaved: () => void }) {
  const path = '/settlements/omissions';
  const { data, error, loading, refresh } = useLoad(
    () => api<{ items: Balance[] }>(path + '?kind=' + kind), kind,
  );
  const { busy, notice, run, reset } = useAction();
  const [id, setId] = useState('');
  const [quantity, setQuantity] = useState('');
  const [reason, setReason] = useState('');
  const source = data?.items.find(row => row.id === id);

  function select(next: string) {
    setId(next);
    setQuantity(data?.items.find(row => row.id === next)?.available ?? '');
    setReason('');
    reset();
  }

  function save() {
    if (!source) return;
    void run(async () => {
      await api(path, 'POST', {
        command_id: commandId(), kind, receipt_id: source.id, expected_version: source.version,
        expected_available: source.available, quantity, reason: reason.trim(),
      });
      select('');
      await refresh();
      onSaved();
      return '漏单已登记，可在后续单据中选择这笔调整。';
    });
  }

  return <div className="card stack">
    <div className="toolbar"><h2>登记漏单</h2>
      <Refresh loading={busy || loading} refresh={() => { select(''); void refresh(); }}/></div>
    <small>仅列出已确认期间内还有余额的收货。登记后，所选数量转为跨期调整，原确认保持不变。</small>
    {error && <p className="error">{error}</p>}
    {data && (data.items.length ? <>
      <label>收货来源
        <select value={source?.id ?? ''} disabled={busy} onChange={e => select(e.target.value)}>
          <option value="">请选择未核对的收货</option>
          {data.items.map(r => <option key={r.id} value={r.id}>
            {r.business_date} · {r.supplier_name} · {r.order_no} · {r.material_name} {r.specification}
            {' · 余 '}{r.available} {r.unit_name} · {r.id.slice(0, 8)}
          </option>)}
        </select>
      </label>
      {source && <div className="row">
        <label>登记数量（{source.unit_name}）<input inputMode="decimal" disabled={busy}
          value={quantity} onChange={e => setQuantity(e.target.value)}/></label>
        <label>漏单原因<input value={reason} disabled={busy} maxLength={1000}
          onChange={e => setReason(e.target.value)}/></label>
        <Button primary disabled={busy || loading || !quantity.trim() || !reason.trim()}
          onClick={save}>转为跨期调整</Button>
      </div>}
    </> : <small>当前没有可转入的收货余额。</small>)}
    {notice}
  </div>;
}
