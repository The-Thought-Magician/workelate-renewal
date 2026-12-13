export type Question = {
  id: string;
  org: string;
  viewer: string;
  task: string;
  at: string;
  text: string;
  task_title?: string | null;
  asker_name?: string | null;
};
export type Outcome = { reserved: boolean; state: string | null; action: string | null };
export type TaskSummary = {
  id: string;
  org: string;
  title: string | null;
  owner_name: string | null;
  due: string | null;
  questions: number;
  lot?: string | null;
  desk?: string | null;
  city?: string | null;
  outcome?: Outcome;
};
export type Rejected = { id: string; table: string; reason: string; summary?: string | null };
export type Claim = {
  id: string;
  table: string;
  by: string;
  from_supplier: boolean;
  percent: number;
  computed_percent: number;
  relation: 'same' | 'lower' | 'higher';
  reason: string | null;
};
export type Draft = { kind: string; to: string; subject: string; text: string; leak_check?: { clean: boolean; found: string[] } };
export type Vote = { by: string; name: string | null; decision: string };
export type ApprovalDetail = {
  max_bps: number | null;
  year_one_limit: number | null;
  quote_revision: number | string | null;
  vp: Vote | null;
  finance: Vote | null;
};
export const GROUPS = ['agreement', 'price', 'approval', 'followup', 'next'] as const;
export type Group = (typeof GROUPS)[number];
export type Answer = {
  q: string | null;
  agreement: Record<string, unknown> | null;
  price: Record<string, unknown> | null;
  approval: Record<string, unknown> | null;
  followup: Record<string, unknown> | null;
  next: Record<string, unknown> | null;
  drafts: { reminder: Draft | null; supplier_hold: Draft | null; note: string | null } | null;
  people?: Record<string, string>;
  approval_detail?: ApprovalDetail | null;
  agent?: { called: boolean; blocked: boolean; shown: string } | null;
  evidence: { support: Record<string, string[]>; rejected: Record<string, Rejected[]>; claims: Claim[] } | null;
};
export type ChatReply = {
  text: string;
  evidence: string[];
  model_used: boolean;
  guard: string[];
  blocked: string | null;
  session: Record<string, unknown>;
};
export type RecordReply = { ok?: boolean; visible: boolean; table?: string; record?: Record<string, unknown>; refused?: string };

export const LANES = ['supplier', 'approvals', 'followup', 'reminders'] as const;
export type Lane = (typeof LANES)[number];
export type TimelineRecord = {
  id: string;
  table: string;
  lane: Lane;
  at: string;
  kind: string;
  summary: string;
  visible: boolean;
  why: 'future' | 'not in force' | 'access' | null;
  role?: 'used' | 'rejected' | 'other' | null;
};
export type TimelineStop = { id: string; at: string; viewer: string; name: string | null; allowed: boolean };
export type Timeline = {
  ok: boolean;
  task: string;
  at: string;
  count: number;
  records: TimelineRecord[];
  markers: { promise_due: string | null; cutoff: string | null; stops: TimelineStop[] };
};
