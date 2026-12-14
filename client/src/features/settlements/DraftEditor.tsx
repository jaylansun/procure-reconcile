import { useState } from 'react';
import { Plus } from 'lucide-react';
import { acceptedFiles, api, commandId, upload } from '../../business';
import { Button, useAction } from '../../Controls';
import { EntrySelect } from '../catalog/EntrySelect';
import type { CatalogData } from '../catalog/catalog';
import type { Fields, Reviewed } from '../documents/documents';
import { blankLine, initialDraft } from './settlements';
import type { Document, Kind, Line } from './settlements';

type Props={ catalog:CatalogData; kind:Kind; reviewed?:Reviewed; doc?:Document;
  cancel:()=>void; saved:(doc:Document)=>void };

export default function DraftEditor({catalog,kind,reviewed,doc,cancel,saved}:Props) {
  const fields=reviewed?.fields as Fields|undefined;
  const [form,setForm]=useState(()=>initialDraft(catalog,fields,doc));
  const [originals]=useState(()=>new Map(form.lines.map((l,i)=>[l.id,fields?.lines?.[i]])));
  const [file,setFile]=useState<File>();
  const [duplicate,setDuplicate]=useState(false);
  const [allow,setAllow]=useState(false);
  const {busy,notice,run}=useAction();
  function patch(index:number,changes:Partial<Line>) {
    setForm({...form,lines:form.lines.map((line,i)=>i===index?{...line,...changes}:line)});
  }
  const save=()=>run(async()=>{
    const original=file ? await upload(file) : undefined;
    const data={...form,kind,acknowledge_duplicate:allow,
      ...(original && {file_id:original.file_id}),
      ...(reviewed && {import_id:reviewed.id,import_version:reviewed.version})};
    try {
      const value=await api<Document>('/settlements'+(doc?'/'+doc.id:''),doc?'PUT':'POST',{
        command_id:commandId(),data,...(doc&&{expected_version:doc.version})
      });
      saved(value);
    } catch(e) {
      if((e as {code?:string}).code==='duplicate_document') setDuplicate(true);
      throw e;
    }
  });
  return <form className="stack" onSubmit={e=>{e.preventDefault(); void save();}}>
    <div className="card stack">
      <div className="toolbar"><h2>{doc?'修改':'新增'}{kind==='bill'?'对账单':'发票'}</h2>
        <Button onClick={cancel} disabled={busy}>取消</Button></div>
      {reviewed && <p className="warnings">已带入复核数据。请核对供应商「{fields?.supplier||'未识别'}」、物料规格、税价口径和期间。重名项需手选。</p>}
      <div className="grid">
        <EntrySelect entries={catalog.suppliers} label="供应商" value={form.supplier_id}
          onChange={supplier_id=>setForm({...form,supplier_id})}/>
        <label>单据编号<input required maxLength={100} value={form.number} onChange={e=>setForm({...form,number:e.target.value})}/></label>
        <label>单据日期<input type="date" required value={form.document_date} onChange={e=>setForm({...form,document_date:e.target.value})}/></label>
      </div>
      <div className="grid">
        <label>期间开始<input required type="date" max={form.period_end} value={form.period_start} onChange={e=>setForm({...form,period_start:e.target.value})}/></label>
        <label>期间结束<input required type="date" min={form.period_start} value={form.period_end} onChange={e=>setForm({...form,period_end:e.target.value})}/></label>
        {!reviewed&&!doc?.import_id&&<label>{doc?.file_id?'替换附件':'附件（选填）'}<input type="file" accept={acceptedFiles} onChange={e=>setFile(e.target.files?.[0])}/></label>}
      </div>
    </div>
    {form.lines.map((line,index)=><div className="card stack" key={line.id}>
      <div className="toolbar"><h3>明细 {index+1}</h3>
        {form.lines.length>1&&<Button onClick={()=>setForm({...form,lines:form.lines.filter(x=>x.id!==line.id)})}>移除</Button>}</div>
      {originals.get(line.id)&&<small>原文　{originals.get(line.id)?.material} · {originals.get(line.id)?.unit}</small>}
      <div className="grid">
        <EntrySelect label="物料及规格" entries={catalog.materials} value={line.material_id} onChange={material_id=>patch(index,{material_id})}/>
        <EntrySelect label="单位" entries={catalog.units} value={line.unit_id} onChange={unit_id=>patch(index,{unit_id})}/>
        <label>订单号（选填）<input maxLength={100} value={line.order_no??''} onChange={e=>patch(index,{order_no:e.target.value})}/></label>
      </div>
      <div className="grid">
        <label>数量<input required pattern="-?[0-9]+([.][0-9]{1,6})?" title="最多6位小数，退货调整用负数" placeholder="退货调整填负数" value={line.quantity} onChange={e=>patch(index,{quantity:e.target.value})}/></label>
        <label>单价<input required pattern="[0-9]+([.][0-9]{1,6})?" title="最多6位小数" value={line.unit_price} onChange={e=>patch(index,{unit_price:e.target.value})}/></label>
        <label>价格口径<select value={line.basis} onChange={e=>patch(index,{basis:e.target.value})}><option value="tax_inclusive">含税单价</option><option value="tax_exclusive">未税单价</option></select></label>
        <label>税率（%）<input required pattern="[0-9]+([.][0-9]{1,4})?" title="最多4位小数" value={line.tax_percent} onChange={e=>patch(index,{tax_percent:e.target.value})}/></label>
        <label>票面含税额（元）<input pattern="-?[0-9]+([.][0-9]{1,2})?" title="最多2位小数" placeholder="留空按行计算" value={line.gross??''} onChange={e=>patch(index,{gross:e.target.value||null})}/></label>
      </div>
    </div>)}
    {duplicate&&<label><input type="checkbox" checked={allow} onChange={e=>setAllow(e.target.checked)}/> 我已核实编号重复，仍需保存此单</label>}
    {notice}
    <div className="toolbar">
      <Button onClick={()=>setForm({...form,lines:[...form.lines,blankLine()]})}><Plus size={14}/>增加明细</Button>
      <Button type="submit" primary disabled={busy}>保存草稿并选择来源</Button>
    </div>
  </form>;
}
