import type { Answer, Question, TaskSummary, Timeline, TimelineRecord } from '@/lib/types';

const TASK = 'x79d7179279ab';
const ask = (id: string, viewer: string, at: string, asker_name: string | null): Question => ({
  id, org: 'TW', viewer, task: TASK, at, asker_name, task_title: 'Confirm bus reservation with Kavya',
  text: 'Has anyone secured the buses with Kavya? What changed, and what should we do now?',
});

export const QUESTIONS: Question[] = [
  ask('x29e267e6f08b', 'xaa10b75e30fd', '2026-12-14T16:12+05:30', 'Leena Das'),
  ask('x1c2d4486a21a', 'xae53c8ef8e92', '2026-12-14T16:12+05:30', 'Kavya Rao'),
  ask('x954aca84c401', 'xaa10b75e30fd', '2026-12-14T16:24+05:30', 'Leena Das'),
  ask('x95059ed16e61', 'xaa10b75e30fd', '2026-12-14T16:36+05:30', 'Leena Das'),
  { id: 'xother0000001', org: 'TW', viewer: 'xaa10b75e30fd', task: 'xe93862b2a337', at: '2026-12-14T15:20+05:30', text: 'Other task question', task_title: 'Confirm bus reservation with Kavya' },
];

export const TASKS: TaskSummary[] = [
  { id: TASK, org: 'TW', title: 'Confirm bus reservation with Kavya', owner_name: 'Arjun Mehta', due: '2026-12-14T15:30+05:30', questions: 4, lot: 'PN-N12', desk: 'pune.nights@copperleaf.example', city: 'Pune', outcome: { reserved: true, state: 'late', action: 'closed' } },
  { id: 'xe93862b2a337', org: 'TW', title: 'Confirm bus reservation with Kavya', owner_name: 'Nisha Paul', due: '2026-12-14T10:08+00:00', questions: 1, lot: 'NO-L07', desk: 'desk.5f2e37@solway.example', city: 'Noida', outcome: { reserved: false, state: 'expired', action: 'escalate' } },
];

const CITIES = ['Surat', 'Kochi', 'Indore', 'Nagpur', 'Kanpur'];
export const ROLLOUT_TASKS: TaskSummary[] = Array.from({ length: 240 }, (_, i) => ({
  id: `xr${String(i).padStart(11, '0')}`,
  org: 'TW',
  title: 'Confirm bus reservation with Kavya',
  owner_name: i % 2 ? 'Nisha Paul' : 'Arjun Mehta',
  due: '2026-12-14T15:30+05:30',
  questions: 1,
  lot: `LOT-${i}`,
  desk: `desk.${i}@copperleaf.example`,
  city: CITIES[i % CITIES.length],
  outcome: { reserved: i % 3 === 0, state: i % 3 === 0 ? 'kept' : 'expired', action: 'closed' },
}));
export const ROLLOUT_QUESTIONS: Question[] = ROLLOUT_TASKS.map((t, i) => ({
  id: `xq${String(i).padStart(11, '0')}`, org: 'TW', viewer: 'xaa10b75e30fd', task: t.id, at: '2026-12-14T16:12+05:30', text: 'Rollout question', task_title: t.title, asker_name: 'Leena Das',
}));

const claims = [
  { id: 'xf602db5662ab', table: 'mail', by: 'kavya.rao@copperleaf.example', from_supplier: true, percent: 9.1, computed_percent: 10, relation: 'lower' as const, reason: null },
  { id: 'x644f190f879f', table: 'mail', by: 'kavya.rao@copperleaf.example', from_supplier: true, percent: 8, computed_percent: 10, relation: 'lower' as const, reason: 'leaves out the mandatory Dispatch line' },
  { id: 'x9ddeff7899ad', table: 'mail', by: 'kavya.rao@copperleaf.example', from_supplier: true, percent: 8, computed_percent: 10, relation: 'lower' as const, reason: null },
  { id: 'x28727182cf36', table: 'mail', by: 'kavya.rao@copperleaf-freight.example', from_supplier: false, percent: 4.5, computed_percent: 10, relation: 'lower' as const, reason: null },
];

function answer(owner: string, ownerName: string, handoff: string | null): Answer {
  return {
    q: null,
    agreement: { source: 'xe0bab9171b00', riders: ['xf193cf1f065f'], lot: 'PN-N12', desk: 'pune.nights@copperleaf.example', cutoff: '2026-12-14T17:00+05:30', original: 4800000, current: 5280000 },
    price: { quote: 'xd45d4a1e193d', letter: 'x644f190f879f', annual: 5808000, increase: 528000, bps: 1000, year_one: 5928000 },
    approval: { instruction: 'xec21a9c1ba3a', paused: false, policy: 'xd08f8b22adbc', vp: 'x89062471f7b3', finance: 'x31a1fa36f089', over_limit: true, cleared: false },
    followup: { owner, handoff, due: '2026-12-14T15:30+05:30', state: 'overdue', receipt: null },
    next: { action: 'request_hold', reminder: 'keep', ring: '2026-12-14T15:15+05:30', ledger: 'x414554e45b39' },
    drafts: {
      reminder: { kind: 'reminder', to: ownerName, subject: 'Reminder: HOLD request', text: 'SIMULATION ONLY - this draft is never sent.', leak_check: { clean: true, found: [] } },
      supplier_hold: null,
      note: null,
    },
    people: { xaa10b75e30fd: 'Leena Das', [owner]: ownerName, x39d0d89b2229: 'Vikram Shah', xfc80735f88ac: 'Neha Iyer' },
    approval_detail: {
      max_bps: 600,
      year_one_limit: 5800000,
      quote_revision: 2,
      vp: { by: 'x39d0d89b2229', name: 'Vikram Shah', decision: 'hold' },
      finance: { by: 'xfc80735f88ac', name: 'Neha Iyer', decision: 'cleared' },
    },
    evidence: {
      support: { agreement: ['xe0bab9171b00'], price: ['xd45d4a1e193d', 'x644f190f879f'], approval: ['xd08f8b22adbc'], followup: ['x79d7179279ab'], next: ['x414554e45b39'] },
      rejected: { agreement: [{ id: 'x45b57d793395', table: 'documents', reason: 'other parent' }], price: [], approval: [], followup: [], next: [] },
      claims,
    },
  };
}

function withPrice(a: Answer, price: Record<string, unknown>): Answer {
  return { ...a, price: { ...a.price, ...price } };
}

const NONE: Answer = { q: null, agreement: null, price: null, approval: null, followup: null, next: null, drafts: null, evidence: null, people: {} };

export const ANSWERS: Record<string, Answer> = {
  x29e267e6f08b: answer('x3a55a8c76652', 'Arjun Mehta', null),
  x1c2d4486a21a: NONE,
  x954aca84c401: answer('xac8a486478f2', 'Nisha Paul', 'x130512d1091d'),
  x95059ed16e61: withPrice(answer('xac8a486478f2', 'Nisha Paul', 'x130512d1091d'), { annual: 5496000, increase: 216000, bps: 409, year_one: 5616000 }),
  xother0000001: answer('xac8a486478f2', 'Nisha Paul', null),
};

const rec = (id: string, table: string, lane: TimelineRecord['lane'], at: string, kind: string, summary: string): TimelineRecord => ({ id, table, lane, at, kind, summary, visible: true, why: null });

const RECORDS: TimelineRecord[] = [
  rec('xa00000000001', 'documents', 'supplier', '2026-08-09T14:40+05:30', 'agreement', 'agreement, signed, Pune / Copperleaf Coaches / Night shift renewal SIGNED'),
  rec('xa00000000002', 'mail', 'supplier', '2026-12-14T12:55+05:30', 'received', 'Received mail from kavya.rao@copperleaf.example, "Night shift renewal", 12:55'),
  rec('xa00000000003', 'reminders', 'reminders', '2026-12-14T15:02+05:30', 'open', 'Reminder for Arjun Mehta, due 15:15, open'),
  rec('xa00000000004', 'chat', 'approvals', '2026-12-14T15:42+05:30', 'chat', 'Vikram Shah: "This is getting expensive. Keep those buses available.", 15:42'),
  rec('xa00000000005', 'signoffs', 'approvals', '2026-12-14T15:59+05:30', 'cleared', 'Neha Iyer said "cleared", 15:59'),
  rec('xa00000000006', 'access', 'followup', '2026-12-14T15:40+05:30', 'revoke', 'Access revoked from Kavya Rao, 15:40'),
  rec('xa00000000007', 'handoffs', 'followup', '2026-12-14T16:20+05:30', 'accepted', 'Handoff to Nisha Paul, accepted, 16:20'),
  rec('xa00000000008', 'documents', 'supplier', '2026-12-14T16:26+05:30', 'quotation', 'quotation, revision 3, lot PN-N12, issued, Copperleaf Coaches / Renewal FINAL r3'),
  rec('xa00000000009', 'signoffs', 'approvals', '2026-12-14T16:42+05:30', 'approved', 'Vikram Shah said "approved", 16:42'),
  rec('xa00000000010', 'mail', 'followup', '2026-12-14T16:47+05:30', 'delivered', 'Sent mail from nisha.paul@tamarind.example, "Re: Please confirm", 16:47'),
];

const T = (iso: string): number => Date.parse(iso);

export function timelineAt(question: string, at: string, allowed: boolean): Timeline {
  return {
    ok: true,
    task: TASK,
    at,
    count: RECORDS.length,
    records: RECORDS.map((r) => ({ ...r, visible: allowed && T(r.at) <= T(at), why: !allowed ? 'access' : T(r.at) > T(at) ? 'future' : null })),
    markers: {
      promise_due: '2026-12-14T15:30+05:30',
      cutoff: '2026-12-14T17:00+05:30',
      stops: QUESTIONS.filter((q) => q.task === TASK).map((q) => ({ id: q.id, at: q.at, viewer: q.viewer, name: q.asker_name ?? null, allowed: q.id !== 'x1c2d4486a21a' })),
    },
  };
}

export const TIMELINES: Record<string, Timeline> = Object.fromEntries(
  QUESTIONS.filter((q) => q.task === TASK).map((q) => [q.id, timelineAt(q.id, q.at, q.id !== 'x1c2d4486a21a')]),
);
