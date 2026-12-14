import { allPages } from '../../business';

export type Entry = {
  id: string; name: string; contact_info?: string | null; specification?: string | null;
  version: number; updated_at: string;
};
export type Conversion = {
  id: string; material_id: string; from_unit_id: string; to_unit_id: string; factor: string; version: number;
};
export const labelFor = (entry: Entry) => [entry.name, entry.specification].filter(Boolean).join(' · ');
export function buildLabels(entries: Entry[]) {
  const labels = new Map<string, string>();
  const seen = new Set<string>();
  const duplicate = new Set<string>();
  for (const entry of entries) {
    const label = labelFor(entry);
    if (seen.has(label)) duplicate.add(label);
    seen.add(label);
  }
  for (const entry of entries) {
    const label = labelFor(entry);
    labels.set(entry.id, duplicate.has(label) ? label + ' · ' + entry.id.slice(0, 8) : label);
  }
  return labels;
}
export async function loadCatalog() {
  const [suppliers, materials, units, conversions] = await Promise.all([
    allPages<Entry>('/suppliers'), allPages<Entry>('/materials'),
    allPages<Entry>('/units'), allPages<Conversion>('/conversions'),
  ]);
  return { suppliers, materials, units, conversions };
}
export type CatalogData = Awaited<ReturnType<typeof loadCatalog>>;
