import Omissions from './features/settlements/Omissions';
import SourceDialog from './features/settlements/SourceDialog';
import type { Lookup } from './features/settlements/SourceDialog';
import { useState } from 'react';
import { ArrowLeft, Download, Plus } from 'lucide-react';
import { api, allPages, commandId, download, useLoad } from './business';
import { Button, Empty, Refresh, useAction } from './Controls';
import { loadCatalog } from './features/catalog/catalog';
import type { Reviewed } from './features/documents/documents';
import DraftEditor from './features/settlements/DraftEditor';
import { basisLabel, states, takeAllocations } from './features/settlements/settlements';
import type { Adjustment, Document, Explanation, Kind, Source, Summary } from './features/settlements/settlements';

const root='/settlements';
type Props={kind:Kind; reviewed?:Reviewed; onLinked:()=>void};

export default function Reconciliation({kind,reviewed,onLinked}:Props) {
  const title=kind==='bill'?'对账单':'发票';
  const [doc,setDoc]=useState<Document>();
  const [edit,setEdit]=useState(Boolean(reviewed));
  const [tab,setTab]=useState<'documents'|'adjustments'>('documents');
  const [query,setQuery]=useState('');
  const {notice,run,busy,reset}=useAction();
  const {data,error,loading,refresh}=useLoad(async()=>{
    const [catalog,docs,credits]=await Promise.all([loadCatalog(),
      allPages<Summary>(root+'?kind='+kind),api<{items:Adjustment[]}>(root+'/adjustments?kind='+kind)]);
    return {catalog,docs,credits:credits.items};
  },kind);
  function open(id:string) {
    void run(async()=>{setDoc(await api<Document>(root+'/'+id));});
  }
  function close() {setDoc(undefined); setEdit(false); onLinked(); reset(); void refresh();}
  if(!data) return <div className="stack"><p className={error?'error':'muted'}>{error||'正在加载资料…'}</p><Refresh loading={loading} refresh={refresh}/></div>;
  if(edit) return <DraftEditor kind={kind} catalog={data.catalog} doc={doc} reviewed={reviewed}
    cancel={()=>{setEdit(false);onLinked();}} saved={value=>{setDoc(value);setEdit(false);onLinked();}}/>;
  if(doc) return <Workbench key={doc.id+':'+doc.version} doc={doc} back={close}
    edit={()=>setEdit(true)} update={setDoc}/>;
  const matches=(...values:string[])=>values.join(' ').toLowerCase().includes(query.trim().toLowerCase());
  const filtered=data.docs.filter(d=>matches(d.supplier_name,d.number,d.document_date,states[d.status]));
  const adjustments=data.credits.filter(a=>matches(a.source.supplier_name,a.source.material_name,a.source.order_no,a.reason));
  return <div className="stack">
    <div className="toolbar"><div className="tabs">
      <button aria-pressed={tab==='documents'} onClick={()=>setTab('documents')}>{title} · {data.docs.length}</button>
      <button aria-pressed={tab==='adjustments'} onClick={()=>setTab('adjustments')}>跨期调整 · {data.credits.length}</button>
    </div><div className="row"><Refresh loading={loading} refresh={refresh}/><Button primary onClick={()=>setEdit(true)}><Plus size={15}/>新增{title}</Button></div></div>
    <div className="toolbar"><input type="search" placeholder="搜索供应商、编号或状态" aria-label="搜索单据" value={query} onChange={e=>setQuery(e.target.value)}/>
      <small>{kind==='invoice'?'发票独立核对，可先于对账单确认':'按实际业务日期筛选收货，发票单独核对'}</small></div>
    {notice}{error&&<p className="error">{error}</p>}
    {tab==='documents' ? filtered.length?<div className="table-wrap"><table>
      <thead><tr><th>单据 / 日期</th><th>供应商</th><th>核对期间</th><th>含税金额</th><th>状态</th><th/></tr></thead>
      <tbody>{filtered.map(d=><tr key={d.id}><td>{d.number}<small>{d.document_date}</small></td><td>{d.supplier_name}</td>
        <td>{d.period_start} 至 {d.period_end}</td><td>¥ {d.gross}</td><td>{states[d.status]}</td>
        <td><Button onClick={()=>open(d.id)} disabled={busy}>{d.status==='confirmed'?'查看快照':'继续核对'}</Button></td></tr>)}</tbody>
    </table></div>:<Empty>{query?'没有匹配的单据':'新增'+title+'，或在单据中心复核原件后转入'}</Empty>:
    <><Omissions kind={kind} onSaved={refresh}/><p className="muted">后续单据中选择相应物料、单位和期间。负调整使用负数量，按来源分配时填写正数。</p>
      {!adjustments.length?<Empty>暂无匹配的调整记录</Empty>:<div className="table-wrap"><table>
        <thead><tr><th>业务日期 / 订单</th><th>供应商 / 物料</th><th>调整量</th><th>调整额</th><th>剩余 / 已用 / 释放</th><th>原因</th><th/></tr></thead>
        <tbody>{adjustments.map(a=><tr key={a.id}><td>{a.business_date}<small>{a.source.order_no}</small></td>
          <td>{a.source.supplier_name}<small>{a.source.material_name}</small></td><td>{a.quantity} {a.source.unit_name}</td>
          <td>¥ {a.gross}</td><td>{a.remaining} / {a.applied} / {a.released}</td><td className="wrap">{a.reason}</td>
          <td>{a.document_id?<Button onClick={()=>open(a.document_id!)}>原确认</Button>:'历史补录'}</td></tr>)}</tbody>
      </table></div>}</>}
  </div>;
}

function Workbench({doc,back,edit,update}:{doc:Document;back:()=>void;edit:()=>void;update:(doc:Document)=>void}) {
  const {run,notice,busy}=useAction();
  const [lookup,setLookup]=useState<Lookup>();
  const sourceLink=(source:Source)=><button type="button" className="text-button source-link"
    onClick={()=>setLookup({type:'order',source})}>{source.order_no}</button>;
  const locked=doc.status==='confirmed';
  const path=root+'/'+doc.id;
  const candidates=useLoad(async()=>locked?{} as Record<string,Source[]>:api<Record<string,Source[]>>(path+'/candidates'));
  const [picks,setPicks]=useState<Record<string,string>>(()=>Object.fromEntries(
    (doc.review?.allocations??[]).map(a=>[a.line_id+':'+a.source_id,a.quantity])));
  const [dirty,setDirty]=useState(false);
  const [reasons,setReasons]=useState<Record<string,string>>({});
  const [explanation,setExplanation]=useState<Explanation>();
  const [ready,setReady]=useState(false);
  const canConfirm=doc.review&&!dirty&&!locked;
  const review=()=>run(async()=>{
    if(!candidates.data) return;
    const allocations=takeAllocations(candidates.data,picks);
    if(Object.values(picks).filter(q=>q.trim()).length!==allocations.length)
      throw new Error('所选来源已变化，请清除分配后重新核对。');
    update(await api<Document>(path+'/review','POST',{command_id:commandId(),expected_version:doc.version,allocations}));
  });
  const confirm=()=>run(async()=>{
    update(await api<Document>(path+'/confirm','POST',{command_id:commandId(),expected_version:doc.version,reasons}));
  });
  const save=(ext:'csv'|'json')=>run(async()=> '已存入下载目录 '+await download(path+'/export?format='+ext,'核对-'+doc.id.slice(0,8)+'.'+ext));
  const original=()=>run(async()=>{
    const file=await api<{original_name:string}>('/files/'+doc.file_id);
    return '已存入下载目录 '+await download('/files/'+doc.file_id+'/content',file.original_name);
  });
  function change(key:string,value:string) {
    setPicks({...picks,[key]:value});setDirty(true);setReady(false);setReasons({});setExplanation(undefined);
  }
  return <div className="stack">
    {lookup&&<SourceDialog lookup={lookup} close={()=>setLookup(undefined)}/>}
    <div className="toolbar"><Button onClick={back} disabled={busy}><ArrowLeft size={15}/>返回列表</Button>
      <div className="row">{doc.import_id&&<Button onClick={()=>setLookup({type:'import',id:doc.import_id!})}>复核记录</Button>}
        {doc.file_id&&<Button onClick={original}><Download size={14}/>原件</Button>}
      {!locked?<><Button onClick={edit} disabled={busy}>修改草稿</Button>
        <Button onClick={()=>{setPicks({});setDirty(true);setReady(false);setReasons({});void candidates.refresh();}}>清空并刷新来源</Button></>:
        <><Button onClick={()=>save('csv')}>导出明细</Button><Button onClick={()=>save('json')}>导出完整快照</Button></>}</div></div>
    <div className="card stack">
      <div className="toolbar"><h2>{doc.number} · {doc.supplier_name}</h2><strong>¥ {doc.gross}</strong></div>
      <div className="toolbar"><small>{doc.period_start} 至 {doc.period_end}　·　单据日期 {doc.document_date}</small>
        <span>{states[doc.status]}　v{doc.version}</span></div>
      {doc.confirmed_at?<small>已于 {new Date(doc.confirmed_at).toLocaleString()} 确认，后续变化单列调整。</small>:
        <small>每条来源可部分分配，填写来源单位的正数。缺少换算关系时，请先在基础资料确认换算。</small>}
    </div>
    {candidates.error&&<p className="error">{candidates.error}</p>}
    {doc.lines.map((line,i)=>{
      const matches=candidates.data?.[line.id]??[];
      const check=dirty?null:doc.review?.comparisons[i];
      const entries=doc.review?.entries.filter(e=>e.line_id===line.id)??[];
      return <section className="card stack" key={line.id}>
        <div className="toolbar"><h3>{i+1}　{line.material_name} {line.specification}</h3>
          <strong>¥ {line.gross}</strong></div>
        <div className="row muted">{line.quantity} {line.unit_name}　×　{basisLabel(line.basis)}单价 {line.unit_price} 元　·　税率 {line.tax_percent}%　·　计算含税额 {line.calculated_gross} 元 {line.order_no&&'　·　'+line.order_no}</div>
        {!locked&&(!matches.length?<p className="muted">{candidates.loading?'正在读取可用来源…':'无匹配来源。请检查供方、期间、物料、换算方向和已确认额度。'}</p>:
          <div className="table-wrap"><table><thead><tr><th>候选订单 / 收货</th><th>业务日期</th><th>可用量</th><th>单价 / 税率</th><th>本次分配</th></tr></thead>
            <tbody>{matches.map(s=>{
              const key=line.id+':'+s.id;
              return <tr key={s.id}><td>{sourceLink(s)} {s.order_match&&' · 编号一致'}<small>{s.receipt_id.slice(0,8)} · v{s.version}</small>
                {s.type==='adjustment'&&<small>{s.sign<0?'退回调整':'补录调整'} · {s.reason}</small>}</td>
                <td>{s.adjustment_date??s.business_date}</td><td>{s.available} {s.unit_name}
                  {s.conversion&&<small>× {s.conversion.factor} → {line.unit_name} · v{s.conversion.version}</small>}</td>
                <td>{basisLabel(s.basis)} {s.unit_price} / {s.tax_percent}%</td>
                <td><input disabled={busy} inputMode="decimal" value={picks[key]??''} aria-label={'分配 '+s.order_no+' '+s.id}
                  placeholder={'按'+s.unit_name+'分配'} onChange={e=>change(key,e.target.value)}/></td></tr>;
            })}</tbody></table></div>)}
        {check&&<>
          {entries.map(e=><small key={e.source.id}>订单 {sourceLink(e.source)} · 来源 {e.source.id.slice(0,8)}（v{e.source.version}） · {e.quantity} {e.source.unit_name} → {e.converted} {line.unit_name} · 来源 ¥ {e.gross} · 分摊 ¥ {e.settled_gross}</small>)}
          <div className={check.issues.length?'warnings':'success'}>{check.issues.length?'差异 · '+check.issues.join('、'):'一致'}　覆盖 {check.covered} {line.unit_name}，依据金额 ¥ {check.expected_gross}，数量差 {check.quantity_difference}，含税差额 ¥ {check.gross_difference}</div>
          {!!check.issues.length&&(locked?<p>接受原因　{doc.reasons?.[line.id]}</p>:
            <label>接受本行差异的原因<textarea required maxLength={1024} disabled={busy} value={reasons[line.id]??''}
              placeholder="如需更正请先修改草稿或调整分配，再重新核对" onChange={e=>{setReasons({...reasons,[line.id]:e.target.value});setReady(false);}}/></label>)}
          {explanation&&<small>{explanation.provider} · {explanation.explanations[line.id]} {explanation.suggestions?.[line.id]}</small>}
        </>}
      </section>;
    })}
    {explanation?.warning&&<p className="warnings">{explanation.warning}</p>}
    {notice}
    {!locked&&<div className="card stack">
      <div className="toolbar">
        <Button primary={!canConfirm} disabled={busy||!candidates.data||!!candidates.error} onClick={review}>{doc.review?'重新核对':'核对来源与差异'}</Button>
        {canConfirm&&<Button disabled={busy} onClick={()=>run(async()=>{
          const result=await api<Explanation>(path+'/explain?expected_version='+doc.version,'POST');
          if(result.version===doc.version) setExplanation(result);
        })}>查看差异解释</Button>}
      </div>
      {canConfirm&&<>
        <label><input type="checkbox" disabled={busy} checked={ready} onChange={e=>setReady(e.target.checked)}/> 已核实来源及全部差异，确认后将保留此版本，后续变动通过调整处理。</label>
        <div className="row"><Button primary disabled={busy||!ready||doc.review!.comparisons.some(c=>c.issues.length&&!reasons[c.line_id]?.trim())}
          onClick={confirm}>确认{doc.kind==='bill'?'对账单':'发票'}</Button></div>
      </>}
    </div>}
  </div>;
}
