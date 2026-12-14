import type { CatalogData, Entry } from '../catalog/catalog';
import type { Fields } from '../documents/documents';
import { commandId, localDate } from '../../business';

export type Kind = 'bill' | 'invoice';
export type Line = {
  id: string; material_id: string; unit_id: string; order_no: string | null;
  quantity: string; unit_price: string; tax_percent: string; basis: string; gross: string | null;
};
export type Draft = {
  supplier_id: string; number: string; document_date: string;
  period_start: string; period_end: string; lines: Line[];
};
export type Summary = Omit<Draft,'lines'> & {
  id: string; kind: Kind; supplier_name: string; version: number;
  status: 'draft' | 'reviewed' | 'confirmed'; gross: string;
};
export type Source = {
  id: string; receipt_id: string; order_id: string; order_no: string; business_date: string; version: number;
  unit_name: string; unit_price: string; tax_percent: string; basis:string; sign:number;
  type:'adjustment' | 'receipt'; available: string; reason?: string; adjustment_date?:string;
  conversion: null | { version: number; factor: string }; order_match: boolean;
};
export type Allocation = {line_id: string; source_id: string; source_version: number;
  quantity:string; conversion_version:number|null};
export type Document = Summary & {
  file_id: string | null; import_id:string|null; confirmed_at?: string; reasons?:Record<string,string>;
  lines: (Line & {material_name:string; specification:string|null; unit_name:string; calculated_gross:string; gross_entered:boolean})[];
  review: null | {
    allocations: Allocation[];
    comparisons: {line_id:string; issues:string[]; covered:string; expected_gross:string;
      gross_difference:string; quantity_difference:string}[];
    entries: {line_id:string; source:Source; quantity:string; converted:string; gross:string; settled_gross:string}[];
  };
};
export type Adjustment = {
  id: string; document_id: string|null; business_date:string; quantity:string; gross:string;
  applied:string; remaining:string; released:string; reason:string;
  source: {material_name:string; supplier_name:string; unit_name:string; order_no:string};
};
export type Explanation = {provider:string; version:number; explanations:Record<string,string>;
  suggestions?:Record<string,string>; warning?:string};
export const states = {draft:'草稿',reviewed:'待确认',confirmed:'已确认'};
export const basisLabel = (basis:string) => basis==='tax_inclusive' ? '含税' : '未税';
export const blankLine = ():Line => ({id: commandId(), material_id:'', unit_id:'', order_no:'',
  quantity:'', unit_price:'', tax_percent:'', basis:'tax_inclusive', gross:null});

function unique(entries:Entry[], name?:string) {
  const matches=entries.filter(e=>e.name===name?.trim());
  return matches.length===1 ? matches[0].id : '';
}

export function initialDraft(catalog:CatalogData, fields?:Fields, doc?:Document):Draft {
  if(doc) {
    const { supplier_id,number,period_start,period_end,document_date }=doc;
    return {supplier_id,number,period_start,period_end,document_date,lines:doc.lines.map(line=>{
      const {id,material_id,unit_id,quantity,unit_price,tax_percent,basis,gross,order_no}=line;
      return {id,material_id,unit_id,quantity,unit_price,tax_percent,basis,gross:line.gross_entered?gross:null,order_no};
    })};
  }
  const day=fields?.document_date || localDate();
  const date=new Date(day+'T12:00:00');
  const month=Number.isNaN(date.getTime()) ? new Date() : date;
  const y=month.getFullYear(), m=month.getMonth();
  return {
    supplier_id:unique(catalog.suppliers,fields?.supplier), number:fields?.number ?? '',
    document_date:day, period_start:localDate(new Date(y,m,1)), period_end:localDate(new Date(y,m+1,0)),
    lines:fields?.lines?.length ? fields.lines.map(x=>({...blankLine(),
      material_id:unique(catalog.materials,x.material), unit_id:unique(catalog.units,x.unit),
      quantity:x.quantity??'', unit_price:x.unit_price??'', tax_percent:x.tax_percent??'',
      gross:x.gross||null})) : [blankLine()],
  };
}

export function takeAllocations(choices:Record<string,Source[]>, picks:Record<string,string>):Allocation[] {
  return Object.entries(choices).flatMap(([line_id,sources])=>sources.filter(
    s=>picks[line_id+':'+s.id]?.trim()).map(s=>({
      line_id,source_id:s.id,source_version:s.version,
      conversion_version:s.conversion?.version??null,quantity:picks[line_id+':'+s.id].trim()
    })));
}
