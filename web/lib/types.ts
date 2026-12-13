export type Question = { id: string; org: string; viewer: string; task: string; at: string; text: string };
export type Rejected = { id: string; table: string; reason: string };
export type Claim = {
  id: string;
  table: string;
  by: string;
  from_supplier: boolean;
  percent: number;
  computed_percent: number;
  relation: 'same' | 'lower' | 'higher';
};
export type Draft = { kind: string; to: string; subject: string; text: string; leak_check?: { clean: boolean; found: string[] } };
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
  evidence: { support: Record<string, string[]>; rejected: Record<string, Rejected[]>; claims: Claim[] } | null;
};
export type ChatReply = { text: string; evidence: string[]; model_used: boolean; guard: string[]; blocked: string | null; session: Record<string, unknown> };
