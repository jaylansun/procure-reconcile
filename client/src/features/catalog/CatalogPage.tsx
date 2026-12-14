import { useState } from 'react';
import { Plus, Pencil } from 'lucide-react';
import { api, commandId, useLoad } from '../../business';
import { Button, Empty, Refresh, useAction } from '../../Controls';
import { buildLabels, loadCatalog } from './catalog';
import type { Entry, Conversion, CatalogData } from './catalog';
import { EntrySelect } from './EntrySelect';

const sections = { suppliers: '供应商', materials: '物料', units: '单位', conversions: '换算关系' };
type Section = keyof typeof sections;
type Master = Exclude<Section, 'conversions'>;

export function entryCommand(section: Master, current: Entry | null, name: string, extra: string) {
  const data = {
    name,
    ...(section === 'materials' && { specification: extra.trim() || null }),
    ...(section === 'suppliers' && { contact_info: extra.trim() || null }),
  };
  return {
    command_id: commandId(), data,
    ...(current && { expected_version: current.version, [section.slice(0, -1) + '_id']: current.id }),
  };
}

function MasterList({ section, rows, refresh }: { section: Master; rows: Entry[]; refresh: () => Promise<void> }) {
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<Entry | null>();
  const { run, busy, notice, reset } = useAction();
  function edit(value?: Entry | null) { setEditing(value); reset(); }
  const filtered = rows.filter(row => [row.name, row.specification, row.contact_info, row.id]
    .join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  const title = sections[section];
  return <>
    <div className="toolbar">
      <input type="search" aria-label={'查找' + title} placeholder={'搜索' + title + '或编号'} value={query} onChange={e => setQuery(e.target.value)} />
      <Button primary disabled={busy} onClick={() => edit(null)}><Plus size={15} />新增{title}</Button>
    </div>
    {editing !== undefined && <form className="card stack" key={editing?.id ?? 'new'} onSubmit={e => {
      e.preventDefault();
      const form = new FormData(e.currentTarget);
      void run(async () => {
        const body = entryCommand(section, editing, String(form.get('name')), String(form.get('extra') ?? ''));
        await api('/' + section + (editing ? '/' + editing.id : ''), editing ? 'PUT' : 'POST', body);
        setEditing(undefined);
        setQuery('');
        await refresh();
        return title + '已保存';
      });
    }}>
      <h2>{editing ? '修改' : '新增'}{title}</h2>
      <div className="grid">
        <label>{title}名称<input autoFocus required name="name" maxLength={section === 'units' ? 50 : 200} defaultValue={editing?.name} /></label>
        {section === 'materials' && <label>规格<input name="extra" maxLength={200} placeholder="例如 M8×30" defaultValue={editing?.specification ?? ''} /></label>}
        {section === 'suppliers' && <label>联系信息<textarea name="extra" maxLength={2000} defaultValue={editing?.contact_info ?? ''} /></label>}
      </div>
      {editing && <small className="muted">资料编号 {editing.id} · 版本 {editing.version} · 修改仅影响后续引用</small>}
      <div className="row"><Button type="submit" primary disabled={busy}>保存</Button><Button disabled={busy} onClick={() => edit()}>取消</Button></div>
    </form>}
    {notice}
    {!filtered.length ? <Empty>{query ? '没有符合条件的资料' : '暂无' + title + '，点击右上角新增'}</Empty>
      : <div className="table-wrap"><table>
        <thead><tr><th>{title}名称</th>{section !== 'units' && <th>{section === 'suppliers' ? '联系信息' : '规格'}</th>}<th>版本</th><th>更新时间</th><th>操作</th></tr></thead>
        <tbody>{filtered.map(row => <tr key={row.id}>
          <td>{row.name}<small title={row.id}>{row.id.slice(0, 8)}</small></td>
          {section !== 'units' && <td className="wrap">{row.specification || row.contact_info || '—'}</td>}
          <td>v{row.version}</td><td>{new Date(row.updated_at).toLocaleString('zh-CN')}</td>
          <td><Button disabled={busy} onClick={() => { edit(row); window.scrollTo(0, 0); }}><Pencil size={13} />修改</Button></td>
        </tr>)}</tbody>
      </table></div>}
  </>;
}

function Conversions({ data, refresh }: { data: CatalogData; refresh: () => Promise<void> }) {
  const { materials, units, conversions } = data;
  const [material, setMaterial] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [factor, setFactor] = useState('');
  const { run, busy, notice, reset } = useAction();
  const unitNames = buildLabels(units);
  const materialNames = buildLabels(materials);
  const matching = conversions.filter(c => c.material_id === material && c.from_unit_id === from && c.to_unit_id === to);
  const version = Math.max(0, ...matching.map(c => c.version));
  function edit(c: Conversion) {
    setMaterial(c.material_id); setFrom(c.from_unit_id); setTo(c.to_unit_id); setFactor(c.factor);
    reset(); window.scrollTo(0, 0);
  }
  return <>
    <form className="card stack" onSubmit={e => {
      e.preventDefault();
      void run(async () => {
        if (from === to) throw new Error('来源单位和目标单位需不同');
        await api('/conversions', 'POST', { command_id: commandId(), material_id: material, from_unit_id: from,
          to_unit_id: to, factor, expected_version: version });
        await refresh();
        return '已确认换算关系';
      });
    }}>
      <h2>按物料确认换算</h2>
      <div className="grid">
        <EntrySelect entries={materials} label="物料与规格" value={material} onChange={setMaterial} />
        <EntrySelect entries={units} label="来源单位" value={from} onChange={setFrom} />
        <EntrySelect entries={units} label="目标单位" value={to} onChange={setTo} />
        <label>换算系数<input required inputMode="decimal" placeholder="例如 12" value={factor} onChange={e => setFactor(e.target.value)} /></label>
      </div>
      <div className="toolbar">
        <span>1 {unitNames.get(from) ?? '来源单位'} = {factor || '？'} {unitNames.get(to) ?? '目标单位'}</span>
        <Button primary type="submit" disabled={busy}>{version ? '更新换算 · 当前 v' + version : '确认换算'}</Button>
      </div>
      {notice}
    </form>
    {conversions.length === 0 ? <Empty>尚无换算关系</Empty> : <div className="table-wrap"><table>
      <thead><tr><th>物料与规格</th><th>换算关系</th><th>版本</th><th>操作</th></tr></thead>
      <tbody>{conversions.map(c => <tr key={c.id + c.version}>
        <td>{materialNames.get(c.material_id)}</td>
        <td>1 {unitNames.get(c.from_unit_id)} = {c.factor} {unitNames.get(c.to_unit_id)}</td>
        <td>v{c.version}</td><td><Button onClick={() => edit(c)}>调整</Button></td>
      </tr>)}</tbody>
    </table></div>}
  </>;
}

export default function Catalog() {
  const [section, setSection] = useState<Section>('suppliers');
  const { data, error, loading, refresh } = useLoad(loadCatalog);
  return <div className="stack">
    <div className="toolbar"><div className="tabs">{(Object.keys(sections) as Section[]).map(id =>
      <button key={id} aria-pressed={section === id} onClick={() => setSection(id)}>{sections[id]} {data?.[id].length}</button>
    )}</div><Refresh loading={loading} refresh={refresh} /></div>
    {error && <p role="alert" className="error">{error}</p>}
    {data && (section === 'conversions' ? <Conversions data={data} refresh={refresh} /> :
      <MasterList key={section} section={section} rows={data[section]} refresh={refresh} />)}
  </div>;
}
