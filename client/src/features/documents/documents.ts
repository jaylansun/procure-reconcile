export const statuses = {
  queued: '排队中', running: '解析中', review: '待复核', reviewed: '已复核',
  linked: '已关联单据', cancelled: '已取消', failed: '解析失败',
};
export type Status = keyof typeof statuses;
export type Job = {
  id: string; file_id: string; filename: string; status: Status; version: number;
  error: string | null; document_id: string | null; created_at: string;
};
export type Evidence = {
  id: string; text: string; page?: number; sheet?: string; cell?: string;
  box?: [number,number,number,number]; hidden?: boolean; formula?: string;
  warning?: string; merged?: string; confidence?: number; format?: string;
};
export type Fields = {
  supplier?: string; number?: string; document_date?: string; evidence_ids?: string[];
  lines: { material?: string; unit?: string; quantity?: string; unit_price?: string;
    tax_percent?: string; gross?: string; evidence_ids?: string[] }[];
};
export type Detail = Job & {
  provider: string; issues: string[]; evidence: Evidence[];
  pages: { page: number; width: number; height: number; method: string }[];
  candidate: Fields; reviewed: Fields | null; events: { status: Status; at: string; seq: number; error?: string }[];
  history: {version: number; fields?: Fields}[];
};
export type Reviewed = { id: string; version: number; fields: Record<string,unknown> };
export type MakeDraft = (kind: 'bill' | 'invoice', reviewed: Reviewed) => void;
export const working = (job: Job) => job.status === 'queued' || job.status === 'running';

export function region(box: NonNullable<Evidence['box']>) {
  const [left, top, width, height] = box.map(n => (n * 100) + '%');
  return { left, top, width, height };
}
