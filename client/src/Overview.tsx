import { ArrowRight, ArrowUpRight, Blocks, CircleCheckBig, ClipboardList, PackageCheck } from 'lucide-react';
import { allPages, useLoad } from './business';
import { Button, Empty, Refresh } from './Controls';
import type { Job } from './features/documents/documents';
import { working } from './features/documents/documents';
import type { Order } from './features/orders/orders';
import { isPositive } from './features/orders/orders';
import type { CatalogData } from './features/catalog/catalog';
import { loadCatalog } from './features/catalog/catalog';

export function overviewStats(orders: Order[], jobs: Job[], catalog: CatalogData) {
  const active = orders.filter(o => o.status === 'active');
  return {
    ready: !!(catalog.suppliers.length && catalog.materials.length && catalog.units.length),
    drafts: orders.length - active.length,
    processing: jobs.filter(working).length,
    review: jobs.filter(j => j.status === 'review').length,
    pending: active.filter(o => o.lines.some(l => isPositive(l.pending))).length,
    due: active.filter(o => o.lines.some(l => isPositive(l.open_quantity) || isPositive(l.replacement_due))).length,
  };
}

export default function Overview({ open }: { open: (page: string) => void }) {
  const { loading, refresh, data, error } = useLoad(async () => {
    const [orders, jobs, catalog] = await Promise.all([allPages<Order>('/orders'), allPages<Job>('/imports'), loadCatalog()]);
    return { recent: orders.slice(0, 6), ...overviewStats(orders, jobs, catalog) };
  });
  return <div className="stack">
    <div className="toolbar"><h2>待办事项</h2><Refresh loading={loading} refresh={refresh} /></div>
    {error && <p className="error" role="alert">{error}</p>}
    {data && <>
      <div className="metrics">
        {[
          {label: '订单草稿', count: data.drafts, icon: ClipboardList, page:'orders'},
          {label: '待收货订单', count: data.due, icon: PackageCheck, page:'receipts'},
          {label: '有问题货订单', count: data.pending, icon: ArrowUpRight, page:'returns'},
          {label: '待复核原件', count: data.review, icon: Blocks, page:'documents'},
        ].map(m => <button className="card metric" key={m.page} onClick={() => open(m.page)}>
          <span className="toolbar">{m.label}<m.icon size={17} /></span>
          <strong>{m.count}</strong>
        </button>)}
      </div>
      {!data.ready && <div className="card toolbar">
        <div className="row"><CircleCheckBig size={18} /><span>创建首张订单前，先录入供应商、物料和单位。</span></div>
        <Button primary onClick={() => open('catalog')}>完善基础资料<ArrowRight size={14} /></Button>
      </div>}
      <div className="toolbar"><h2>最近订单</h2><Button onClick={() => open('orders')}>全部订单<ArrowRight size={14} /></Button></div>
      {!data.recent.length ? <Empty>创建并保存采购订单后，可在这里查看最近记录</Empty> :
        <div className="table-wrap"><table><thead><tr><th>订单号</th><th>供应商</th><th>业务日期</th><th>含税金额</th><th>状态</th></tr></thead>
          <tbody>{data.recent.map(order => <tr key={order.id}>
            <td>{order.order_no}</td><td>{order.supplier_name}</td><td>{order.business_date}</td><td>¥{order.gross}</td>
            <td><span className="status">{order.status === 'draft' ? '草稿' : '已生效'}</span></td>
          </tr>)}</tbody>
        </table></div>}
      <div className="toolbar"><h2>常用操作</h2>{data.processing > 0 && <span className="status">{data.processing} 份原件解析中</span>}</div>
      <div className="row">
        <Button primary onClick={() => open('documents')}>导入原件</Button>
        <Button onClick={() => open('reconciliation')}>供应商对账</Button>
        <Button onClick={() => open('invoices')}>核对发票</Button>
      </div>
    </>}
  </div>;
}
