import { useState } from 'react';
import { ArrowLeft, Plus } from 'lucide-react';
import { allPages, api, commandId, useLoad } from '../../business';
import { Button, Empty, Refresh, useAction } from '../../Controls';
import { loadCatalog } from '../catalog/catalog';
import { Fulfilment, History, Lines } from './Events';
import OrderEditor from './OrderEditor';
import type { Order } from './orders';

export default function Orders({ page }: { page: string }) {
  const managing = page === 'orders';
  const [query, setQuery] = useState('');
  const [selectedId, select] = useState('');
  const [editing, edit] = useState(false);
  const [latest, setLatest] = useState<Order>();
  const [msg, setMsg] = useState('');
  const { run, busy, notice, reset } = useAction();
  const { data, error, refresh, loading } = useLoad(async () => {
    const [orders, catalog] = await Promise.all([allPages<Order>('/orders'), loadCatalog()]);
    return { orders, catalog };
  });
  const orders = data?.orders ?? [];
  const rows = orders.filter(o => (managing || o.status === 'active') &&
    [o.order_no, o.supplier_name, ...o.lines.map(l => l.material_name)].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  const fetched = orders.find(o => o.id === selectedId);
  const current = latest && latest.id === selectedId && (!fetched || latest.version > fetched.version) ? latest : fetched;
  function open(id = '', editor = false) {
    select(id); edit(editor); setMsg(''); reset(); window.scrollTo(0, 0);
  }
  function save(result: Order) {
    setLatest(result);
    open(result.id);
    setMsg(result.order_no + ' · 版本 ' + result.version + ' 已保存');
    void refresh();
  }
  return <div className="stack">
    {!editing && <div className="toolbar">
      {current ? <Button onClick={() => open()}><ArrowLeft size={14} />返回列表</Button> :
        <input aria-label="搜索订单" type="search" placeholder="搜索订单号、供应商或物料" value={query} onChange={e => setQuery(e.target.value)} />}
      <div className="row">
        <Refresh loading={loading} refresh={() => { reset(); setMsg(''); void refresh(); }} />
        {!current && managing && <Button primary disabled={!data} onClick={() => open('', true)}><Plus size={15} />新建订单</Button>}
      </div>
    </div>}
    {error && <p className="error" role="alert">{error}</p>}
    {notice}
    {msg && <p className="success" role="status">{msg}</p>}
    {editing && data ? <OrderEditor catalog={data.catalog} original={current ?? null} onSave={save} close={() => edit(false)} />
      : current ? <>
        <div className="card stack">
          <div className="toolbar">
            <div className="row"><h2>{current.order_no}</h2>
              <span className="status">{current.status === 'active' ? '已生效' : '草稿'} · v{current.version}</span>
            </div>
            <div className="row"><Button disabled={busy} onClick={() => open(current.id, true)}>{current.status === 'active' ? '追加变更' : '编辑草稿'}</Button>
              {current.status === 'draft' && <Button primary disabled={busy} onClick={() => void run(async () => {
                save(await api<Order>('/orders/' + current.id + '/activate', 'POST', { command_id: commandId(), expected_version: current.version }));
              })}>确认生效</Button>}
            </div>
          </div>
          <div className="toolbar"><span>{current.supplier_name} · {current.business_date}</span>
            <span className="row"><span className="muted">未税 ¥{current.net} + 税额 ¥{current.tax}</span><strong>含税 ¥{current.gross}</strong></span>
          </div>
          <Lines lines={current.lines} />
          <p className="muted">问题量包含超收及约定待退。金额按当前约定量计算，退货减量单独列示。</p>
        </div>
        {current.status === 'active' && <Fulfilment order={current} key={current.version} initial={page === 'returns' ? 'return' : 'receive'} onSave={save} />}
        <History order={current} />
      </> : data && (!rows.length ? <Empty>{query ? '没有匹配的订单' : managing ? '暂无订单，请先维护基础资料，再创建采购订单' : '暂无生效订单，请先在采购订单页确认生效'}</Empty> :
        <div className="table-wrap"><table>
          <thead><tr><th>订单号 / 日期</th><th>供应商</th><th>采购明细</th><th>含税金额</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>{rows.map(o => <tr key={o.id}>
            <td>{o.order_no}<small>{o.business_date}</small></td><td>{o.supplier_name}</td>
            <td>{o.lines[0]?.material_name} · {o.lines.length} 行
              {!managing && <small>{o.receipts.length} 批收货 · {o.events.filter(e => e.action === 'return' && !e.reversed).length} 次退货</small>}</td>
            <td>¥{o.gross}</td><td><span className={'status ' + (o.status === 'active' ? 'status-success' : '')}>{o.status === 'active' ? '已生效' : '草稿'}</span></td>
            <td><Button onClick={() => open(o.id)}>{managing ? '查看订单' : page === 'receipts' ? '收货与处置' : '退货与补交'}</Button></td>
          </tr>)}</tbody>
        </table></div>)}
  </div>;
}
