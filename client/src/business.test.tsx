import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { invoke } from '@tauri-apps/api/core';
import { allPages, api, localDate, resetRetries, upload } from './business';
import { entryCommand } from './features/catalog/CatalogPage';
import { buildLabels } from './features/catalog/catalog';
import { eventCommand, lineDraft } from './features/orders/orders';
import type { Order, OrderLine } from './features/orders/orders';
import { Fulfilment, Lines } from './features/orders/Events';
import { region } from './features/documents/documents';
import { overviewStats } from './Overview';
import { initialDraft, takeAllocations } from './features/settlements/settlements';
import type { Source, Document } from './features/settlements/settlements';

vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(), isTauri: () => true }));
const mock = vi.mocked(invoke);
afterEach(() => { mock.mockReset(); resetRetries(); });

describe('原生请求与命令重放', () => {
  it('读取所有分页，保留已有查询条件', async () => {
    mock.mockResolvedValueOnce({ items: Array.from({ length: 100 }, (_,i) => i) })
      .mockResolvedValueOnce({ items: [100] });
    const rows = await allPages<number>('/orders?status=draft');
    expect(rows).toHaveLength(101);
    expect(mock.mock.calls[1][1]).toMatchObject({ path: '/orders?status=draft&limit=100&offset=100' });
  });

  it('网络中断只复用同一提交的命令号，成功后再次提交产生新编号', async () => {
    mock.mockRejectedValueOnce({ code: 'NETWORK_FAILURE', message: '请求中断' })
      .mockResolvedValue({ version: 2 });
    const save = (id: string, name = '采购件') => api('/materials', 'POST', { command_id: id, data: { name } });
    await expect(save('first')).rejects.toThrow('请求中断');
    await save('other','采购件 2');
    await save('retry');
    await save('next');
    expect(mock.mock.calls.map(call => (call[1] as {body:{command_id:string}}).body.command_id))
      .toEqual(['first','other','first','next']);
  });

  it('文件只传二进制与编码后的文件名，拒绝空文件', async () => {
    const file = new File(['test'], '核对 1+2.pdf');
    mock.mockResolvedValue({ file_id: 'file' });
    await upload(file);
    expect(mock.mock.calls[0][1]).toBeInstanceOf(ArrayBuffer);
    expect(mock.mock.calls[0][2]).toMatchObject({ headers: { 'x-file-name': encodeURIComponent(file.name) } });
    await expect(upload(new File([], '空文件.pdf'))).rejects.toThrow('非空');
    expect(mock).toHaveBeenCalledTimes(1);
  });
});

const line = { id: 'line', material_id: 'm', material_name: '螺栓', specification: 'M8×30', unit_id: 'u', unit_name: '件',
  quantity: '100', unit_price: '10.000001', basis: 'tax_inclusive', tax_percent: '13.0000',
  original_quantity: '100', due:'100', accepted:'90', pending:'10', open_quantity:'0', excess:'0',
  arrived:'100', replacement_due:'0', reduced:'0', net:'884.96', tax:'115.04', gross:'1000.00' } satisfies OrderLine;
const order = { id:'order', supplier_id:'s', supplier_name:'示例', business_date:'2026-12-14', status:'active',
  version:2, order_no:'PO-01', lines:[line], events:[], receipts:[], net:'884.96', tax:'115.04', gross:'1000.00' } satisfies Order;

describe('资料、订单与履约', () => {
  it('同名不同规格分开选择，修改保留稳定 id 和版本', () => {
    const entry = { id:'m',name:'螺栓',specification:'M8×30',version:3,updated_at:'' };
    const entries = [entry, { ...entry, id:'m2',specification:'M8×40' }];
    expect([...buildLabels(entries).values()]).toEqual(['螺栓 · M8×30','螺栓 · M8×40']);
    expect(entryCommand('materials', entry, '标准件', '')).toMatchObject({
      material_id:'m',expected_version:3,data:{name:'标准件',specification:null},
    });
    expect(entryCommand('units', null, '盒','').data).toEqual({ name:'盒' });
  });

  it('编辑时只提交可写字段和原行号，不改变精度', () => {
    expect(lineDraft(line)).toEqual({ id:'line',material_id:'m',unit_id:'u',quantity:'100',unit_price:'10.000001',
      tax_percent:'13.0000',basis:'tax_inclusive' });
    expect(localDate(new Date(2026,0,1,0,12))).toBe('2026-01-01');
  });

  it('未纳入的超收退回自动排除补交和减量，补货保留来源退货', () => {
    const fields = new FormData();
    for (const [k,v] of Object.entries({ business_date:'2026-12-14', receipt_id:'receipt', quantity:'5',
      category:'excess', obligation:'reduce', replacement_id:'event', order_line_id:'line', arrived:'5',
      accepted:'4',problem:'1',reason:'退货' })) fields.set(k,v);
    expect(eventCommand(fields,'return',order)).toMatchObject({ obligation:'none',expected_version:2,category:'excess' });
    const receive = eventCommand(fields,'receive',order,'attachment');
    expect(receive).toMatchObject({ replacement_id:'event',file_id:'attachment',arrived:'5',accepted:'4',problem:'1' });
    expect(receive).not.toHaveProperty('obligation');
  });

  it('履约视图分别展示应交、净接受、超收和各类处置动作', () => {
    const html = renderToStaticMarkup(<><Lines lines={[line]} /><Fulfilment order={order} onSave={() => {}} initial="receive" /></>);
    for (const text of ['应交','净接受','超收','M8×30','10.000001','取消约定','实际退货','约定换货','转为接受','冲销记录']) {
      expect(html).toContain(text);
    }
    expect(overviewStats([order], [], { suppliers:[], materials:[], units:[], conversions:[] }))
      .toMatchObject({ pending:1,due:0,drafts:0,ready:false });
  });

  it('证据区域以页面百分比定位，随预览缩放', () => {
    expect(region([0.25, 0.125, 0.5, 0.25])).toEqual({ left:'25%',top:'12.5%',width:'50%',height:'25%' });
  });
});

describe('独立核对草稿与来源版本', () => {
  it('复核草稿按单据日期计算自然月，重名物料不得自动分配', () => {
    const entry = { id:'m', name:'螺栓', specification:'M8×30', version:3, updated_at:'' };
    const draft = initialDraft({
      suppliers:[{ ...entry,id:'s',name:'采购公司' }],
      materials:[entry, { ...entry,id:'m2',specification:'M8×40' }],
      units:[{ ...entry,id:'u',name:'件' }],
      conversions:[],
    }, {
      number:'A01', supplier:'采购公司', document_date:'2024-02-12',
      lines:[{material:'螺栓',unit:'件',quantity:'-1.000001',unit_price:'1.25',tax_percent:'13.0000',gross:'-1.42'}],
    });
    expect(draft).toMatchObject({
      period_start:'2024-02-01',period_end:'2024-02-29',supplier_id:'s',
      lines:[{material_id:'',unit_id:'u',quantity:'-1.000001',unit_price:'1.25',tax_percent:'13.0000',gross:'-1.42'}],
    });
  });

  it('修改草稿保留票面金额，自动计算的金额交由后台重算', () => {
    const savedLine = { ...line, order_no:null, calculated_gross:'1000.00', gross_entered:false };
    const doc: Document = {
      id:'document',kind:'invoice',status:'draft',version:1,supplier_id:'s',supplier_name:'供应商',number:'FP01',
      period_start:'2026-12-01',period_end:'2026-12-31',document_date:'2026-12-12',
      review:null,file_id:null,import_id:null,gross:'1999.99',
      lines:[savedLine,{ ...savedLine,id:'other',gross_entered:true,gross:'999.99' }],
    };
    const result = initialDraft({ suppliers:[],materials:[],units:[],conversions:[] }, undefined, doc);
    expect(result.lines.map(r => r.gross)).toEqual([null, '999.99']);
  });

  it('跨行部分分配保留来源版本和换算版本，空白值不占用额度', () => {
    const source: Source = {
      id:'receipt',receipt_id:'receipt',order_id:'order',order_no:'PO-A',business_date:'2026-12-12',version:2,
      unit_name:'箱',unit_price:'100',tax_percent:'13',basis:'tax_inclusive',sign:1,
      available:'10',type:'receipt',order_match:true,conversion:{version:4,factor:'12'},
    };
    const result = takeAllocations({ a:[source], b:[{ ...source,conversion:null }], c:[source] }, {
      'a:receipt':' 1.000001 ', 'b:receipt':'3', 'c:receipt':' ',
    });
    expect(result).toEqual([
      {line_id:'a',source_id:'receipt',source_version:2,conversion_version:4,quantity:'1.000001'},
      {line_id:'b',source_id:'receipt',source_version:2,conversion_version:null,quantity:'3'},
    ]);
  });
});

it('长原件名与系统保留名按稳定编号下载', async()=>{
  const {downloadName}=await import('./business');
  const path='/files/ae21-e312/content';
  expect(downloadName(path,'订单'.repeat(48)+'.pdf')).toBe('ae21-e312.pdf');
  expect(downloadName(path,'con.xls')).toBe('ae21-e312.xls');
  expect(downloadName(path,'三月明细.xlsx')).toBe('三月明细.xlsx');
});
