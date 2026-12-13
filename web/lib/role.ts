import type { Answer, TimelineRecord } from './types';
import { GROUPS } from './types';

/** What a record did to the answer at the selected stop, as the engine reports it. */
export type Role = 'used' | 'rejected' | 'other';

export const ROLE_LABEL: Record<Role, string> = {
  used: 'Used as evidence',
  rejected: 'Rejected',
  other: 'Valid, not deciding',
};

/** Classes that colour a dot or chip by role, from the theme tokens. */
export const ROLE_RING: Record<Role, string> = {
  used: 'border-good text-good ring-2 ring-good/40',
  rejected: 'border-bad text-bad ring-2 ring-bad/40',
  other: 'border-warn text-warn ring-2 ring-warn/40',
};

/** Role per record ID: the answer's evidence and rejected lists, then the API's role for the rest. */
export function rolesOf(answer: Answer | null | undefined, records: readonly TimelineRecord[] = []): Map<string, Role> {
  const out = new Map<string, Role>();
  for (const r of records) if (r.role) out.set(r.id, r.role);
  for (const g of GROUPS) {
    for (const id of answer?.evidence?.support?.[g] ?? []) out.set(id, 'used');
    for (const r of answer?.evidence?.rejected?.[g] ?? []) out.set(r.id, 'rejected');
  }
  return out;
}
