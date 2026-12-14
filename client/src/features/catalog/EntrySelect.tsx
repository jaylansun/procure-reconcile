import { buildLabels } from './catalog';
import type { Entry } from './catalog';

export function EntrySelect({ entries, label, value, onChange, disabled = false }: {
  entries: Entry[]; label: string; value: string; onChange: (value: string) => void; disabled?: boolean;
}) {
  const options = buildLabels(entries);
  return <label>{label}
    <select required disabled={disabled} value={value} onChange={e => onChange(e.target.value)}>
      <option value="">{entries.length ? '请选择' : '请先在基础资料中新增'}</option>
      {[...options].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
    </select>
  </label>;
}
