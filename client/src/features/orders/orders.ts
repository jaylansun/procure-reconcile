import { commandId } from '../../business';

export type LineDraft = {
  id?: string; material_id: string; unit_id: string; quantity: string; unit_price: string;
  basis: 'tax_inclusive' | 'tax_exclusive'; tax_percent: string;
};
export type OrderLine = LineDraft & {
  id: string; material_name: string; unit_name: string; specification: string | null;
  net: string; tax: string; gross: string; original_quantity: string;
  reduced: string; open_quantity: string; due: string; arrived: string; accepted: string; pending: string; excess: string; replacement_due: string;
};
export type Receipt = {
  id: string; order_line_id: string; business_date: string; arrived: string; initial_accepted: string;
  initial_problem: string; accepted: string; pending: string; reserved: string; excess: string; reversed: boolean;
};
export type EntryEvent = {
  id: string; action: string; business_date: string; reason: string | null;
  receipt_id: string | null; order_line_id: string | null; version: number; quantity: string | null;
  related_id: string | null; corrects_id: string | null; remaining: string; reversed: boolean; details: Record<string, unknown> & {
    lines?: OrderLine[]; file_id?: string; obligation?: string; category?: string;
  };
};
export type Order = {
  id: string; order_no: string; business_date: string; supplier_id: string; supplier_name: string;
  version: number; status: 'active' | 'draft'; net: string; tax: string; gross: string; lines: OrderLine[];
  receipts: Receipt[]; events: EntryEvent[];
};
export function lineDraft(line?: OrderLine): LineDraft {
  return line ? {
    id: line.id, material_id: line.material_id, unit_id: line.unit_id, quantity: line.quantity,
    unit_price: line.unit_price, tax_percent: line.tax_percent, basis: line.basis,
  } : { material_id: '', unit_id: '', quantity: '', unit_price: '', tax_percent: '0', basis: 'tax_inclusive' };
}
export const priceText = (line: OrderLine) => (line.basis === 'tax_inclusive' ? '含税' : '未税') + ' ¥' + line.unit_price + ' · ' + line.tax_percent + '%';
export const lineText = (line: OrderLine) => [line.material_name, line.specification].filter(Boolean).join(' · ');
export const isPositive = (value?: string) => !!value && /[1-9]/.test(value);
export const eventNames: Record<string, string> = {
  create: '创建草稿', edit: '编辑草稿', amend: '订单变更', activate: '生效',
  receive: '登记收货', accept: '转为接受', plan_return: '安排退回', exchange: '约定换货',
  return: '实际退货', cancel: '取消约定', reverse: '冲销记录',
};

// 各业务动作只提交适用字段。精确数值始终保留字符串，服务端校验额度和精度。
export function eventCommand(form: FormData, action: string, order: Order, fileId?: string) {
  const field = (key: string) => String(form.get(key) ?? '').trim() || undefined;
  const base = { command_id: commandId(), expected_version: order.version, business_date: field('business_date'),
    action, reason: field('reason') };
  if (action === 'receive') return {
    ...base, order_line_id: field('order_line_id'), arrived: field('arrived'), accepted: field('accepted'),
    problem: field('problem'), replacement_id: field('replacement_id'), corrects_id: field('corrects_id'), file_id: fileId,
  };
  if (action === 'reverse' || action === 'cancel') return { ...base, event_id: field('event_id') };
  const item = { ...base, receipt_id: field('receipt_id'), quantity: field('quantity') };
  if (action === 'return') return {
    ...item, category: field('category'), obligation: field('category') === 'excess' ? 'none' : field('obligation'),
    event_id: field('event_id'), corrects_id: field('corrects_id'), file_id: fileId,
  };
  return item;
}
