import { GROUPS, type Answer, type Claim, type Group, type Question, type Rejected } from './types';
import { flatten, humanTimes, inr, istClock, istStamp, percent } from './format';

export type Seg = string | { id: string } | { person: string };
export type Line = Seg[];

export const GROUP_LABEL: Record<Group, string> = {
  agreement: 'Agreement',
  price: 'Price',
  approval: 'Approvals',
  followup: 'Follow-up',
  next: 'Next step',
};

const FIELD_LABEL: Record<string, string> = {
  source: 'Signed contract', riders: 'Riders', lot: 'Lot', desk: 'Booking desk', cutoff: 'Cut-off',
  original: 'Original annual charge', current: 'Current annual charge',
  quote: 'Quote', letter: 'Supplier letter', annual: 'New annual charge', increase: 'Real increase',
  bps: 'Increase rate', year_one: 'Year-one total',
  instruction: 'Latest VP instruction', paused: 'Supplier contact paused', policy: 'Room policy',
  vp: 'VP sign-off', finance: 'Finance sign-off', over_limit: 'Over a limit', cleared: 'Cleared',
  owner: 'Owner', handoff: 'Accepted handoff', due: 'Promise due', state: 'Follow-up state', receipt: 'HOLD receipt',
  action: 'Action', reminder: 'Reminder', ring: 'Reminder rings', ledger: 'Reminder record',
};
const RECORD_FIELDS = new Set(['source', 'riders', 'quote', 'letter', 'instruction', 'policy', 'vp', 'finance', 'handoff', 'receipt', 'ledger']);
const AMOUNT = new Set(['original', 'current', 'annual', 'increase', 'year_one']);

export const ACTION_TEXT: Record<string, string> = {
  closed: 'Closed. The temporary reservation is complete. Price remains a separate issue.',
  escalate: 'Escalate. The cut-off passed without a valid request: flag the missed window internally and do not claim the buses are secured.',
  pause_contact: 'Pause contact. The VP has paused supplier contact: ask the owner to resolve the pause internally.',
  review_price: 'Review price. Both approvals are in: show the approved figures for human review. The reservation is still open.',
  request_hold: 'Request hold. Prepare a capacity-only request to the booking desk and keep time for a decision on price.',
};
const REMINDER_TEXT: Record<string, string> = {
  create: 'create the one reminder for this task',
  replace: 'replace the earlier reminder, which has another owner or time',
  keep: 'keep the existing reminder, it already matches',
  cancel: 'cancel the live reminder',
  none: 'no reminder needed',
};

export function str(v: unknown): string {
  return typeof v === 'string' ? v : '';
}

export function hasAccess(a: Answer | null | undefined): boolean {
  return !!a && GROUPS.some((g) => a[g] !== null);
}

/** Staff id to name, from the answers' people maps, reminder drafts and the questions' asker names. */
export function namesFrom(answers: Iterable<Answer>, questions: readonly Question[] = []): Map<string, string> {
  const names = new Map<string, string>();
  for (const q of questions) if (q.asker_name) names.set(q.viewer, q.asker_name);
  for (const a of answers) {
    const owner = str(a.followup?.owner);
    const to = a.drafts?.reminder?.to;
    if (owner && to) names.set(owner, to);
    for (const [id, name] of Object.entries(a.people ?? {})) names.set(id, name);
  }
  return names;
}

export function who(id: string, names: Map<string, string>): string {
  return names.get(id) ?? id;
}

export type Chip = { key: string; label: string; tone: 'good' | 'bad' | 'warn' | 'neutral' };

export function chipsOf(a: Answer): Chip[] {
  const chips: Chip[] = [];
  const f = a.followup;
  if (f) {
    const reserved = f.receipt !== null && f.receipt !== undefined;
    chips.push({ key: 'reserved', label: reserved ? 'Reserved: yes' : 'Reserved: no', tone: reserved ? 'good' : 'bad' });
    const state = str(f.state);
    chips.push({ key: 'state', label: `Follow-up: ${state}`, tone: state === 'kept' ? 'good' : state === 'open' ? 'neutral' : 'warn' });
  } else {
    chips.push({ key: 'reserved', label: 'Reserved: cannot say', tone: 'neutral' });
  }
  if (a.approval) {
    chips.push({ key: 'cleared', label: a.approval.cleared ? 'Cleared' : 'Not cleared', tone: a.approval.cleared ? 'good' : 'warn' });
    if (a.approval.paused) chips.push({ key: 'paused', label: 'Contact paused', tone: 'bad' });
    if (a.approval.over_limit) chips.push({ key: 'over', label: 'Over limit', tone: 'bad' });
  }
  return chips;
}

export const LEGEND: { label: string; meaning: string }[] = [
  { label: 'Reserved: yes / no', meaning: 'Whether a valid HOLD request reached the booking desk.' },
  { label: 'Follow-up: open', meaning: 'The promise is not due yet.' },
  { label: 'Follow-up: overdue', meaning: 'The promise is past due and no valid request was sent.' },
  { label: 'Follow-up: late', meaning: 'The request was sent, but after the promise was due.' },
  { label: 'Follow-up: kept', meaning: 'The request was sent in time.' },
  { label: 'Follow-up: expired', meaning: 'The supplier cut-off has passed.' },
  { label: 'Cleared', meaning: 'Both VP and Finance approved the current quote.' },
  { label: 'Contact paused', meaning: 'The VP told the owner not to contact the supplier.' },
  { label: 'Over limit', meaning: 'The quote exceeds the room policy limit.' },
];

export type CardData = { key: string; title: string; question: string; lines: Line[]; muted?: boolean };

export function cardsOf(a: Answer): CardData[] {
  return [reserved(a), next(a), responsible(a), approvals(a), price(a)];
}

function reserved(a: Answer): CardData {
  const base = { key: 'reserved', title: 'Reserved', question: 'Are the buses reserved?' };
  const f = a.followup;
  const t = a.agreement;
  if (!f || !t) return { ...base, muted: true, lines: [['Cannot say: the agreement text gives no desk, schedule code or cut-off.']] };
  const due = istStamp(str(f.due));
  if (f.receipt) {
    return { ...base, lines: [['Yes. A valid HOLD request reached ', str(t.desk), ' (mail ', { id: str(f.receipt) }, `), ${str(f.state)} against the promise due ${due}.`]] };
  }
  const cutoff = istStamp(str(t.cutoff));
  const state =
    f.state === 'open' ? `The promise is still open and is due ${due}.`
    : f.state === 'overdue' ? `The promise was due ${due} and is overdue.`
    : `The supplier cut-off ${cutoff} has passed.`;
  return {
    ...base,
    lines: [
      [`No. No valid HOLD request for lot ${str(t.lot)} has reached ${str(t.desk)} before the cut-off ${cutoff}.`],
      [state],
      ['Do not tell anyone the buses are secured.'],
    ],
  };
}

function responsible(a: Answer): CardData {
  const base = { key: 'responsible', title: 'Responsible', question: 'Who is responsible now?' };
  const f = a.followup;
  if (!f) return { ...base, muted: true, lines: [['Cannot say: there is no follow-up on record.']] };
  const owner = { person: str(f.owner) };
  const lines: Line[] = [
    f.handoff ? [owner, ', through accepted handoff ', { id: str(f.handoff) }, '.'] : [owner, ', the task owner; no handoff has been accepted.'],
  ];
  if ((a.evidence?.rejected.followup ?? []).some((r) => r.table === 'handoffs' && r.reason.startsWith('handoff only'))) {
    lines.push(['A proposed handoff changes nothing until it is accepted.']);
  }
  return { ...base, lines };
}

function price(a: Answer): CardData {
  const base = { key: 'price', title: 'Price', question: 'What is the real increase?' };
  const t = a.agreement;
  const p = a.price;
  const lines: Line[] = [];
  if (t) {
    const riders = Array.isArray(t.riders) ? t.riders.length : 0;
    lines.push([`Original annual charge ${inr(Number(t.original))}; current annual charge ${inr(Number(t.current))} with ${riders} ${riders === 1 ? 'rider' : 'riders'}.`]);
  }
  if (!p) {
    lines.push(['No eligible quote: no issued, effective quote on this lot came in a received mail from the supplier sender.']);
    return { ...base, lines };
  }
  lines.push(['Latest valid quote ', { id: str(p.quote) }, ' in letter ', { id: str(p.letter) }, `: annual ${inr(Number(p.annual))}.`]);
  lines.push([`Real increase ${inr(Number(p.increase))} a year = ${percent(Number(p.bps))} (${String(p.bps)} bps). Year-one total ${inr(Number(p.year_one))}, which adds the one-time mobilisation.`]);
  return { ...base, lines };
}

function approvals(a: Answer): CardData {
  const base = { key: 'approvals', title: 'Approvals', question: 'Who approved which version, and is contact paused?' };
  const ap = a.approval;
  if (!ap) return { ...base, muted: true, lines: [['Nothing on record.']] };
  const lines: Line[] = [];
  if (!ap.policy) {
    lines.push(['No room policy is on record.']);
  } else {
    const d = a.approval_detail;
    const limits =
      d && d.max_bps !== null && d.year_one_limit !== null ? `: increase limit ${percent(d.max_bps)}, year-one limit INR ${inr(d.year_one_limit)}.` : '.';
    lines.push(['Policy ', { id: str(ap.policy) }, limits]);
    if (!a.price) {
      lines.push(['No quote to approve.']);
    } else {
      const revision = d?.quote_revision !== null && d?.quote_revision !== undefined ? ` (revision ${d.quote_revision})` : '';
      lines.push(['Quote ', { id: str(a.price.quote) }, `${revision}${ap.over_limit ? ' is over a limit.' : ' is within the limits.'}`]);
      for (const [label, key, vote] of [['VP', 'vp', d?.vp], ['Finance', 'finance', d?.finance]] as const) {
        if (!ap[key]) lines.push([`${label}: no sign-off on this quote.`]);
        else if (vote) lines.push([`${label} `, { person: vote.by }, ` said "${vote.decision}" on sign-off `, { id: str(ap[key]) }, '.']);
        else lines.push([`${label}: sign-off `, { id: str(ap[key]) }, '.']);
      }
      lines.push([`Cleared for this quote: ${ap.cleared ? 'yes' : 'no'}.`]);
    }
  }
  if (ap.instruction) {
    lines.push([`Contact with the supplier is ${ap.paused ? 'PAUSED' : 'not paused'} (latest VP instruction `, { id: str(ap.instruction) }, ').']);
  } else {
    lines.push(['Contact with the supplier is not paused (no VP instruction on this task).']);
  }
  return { ...base, lines };
}

function next(a: Answer): CardData {
  const base = { key: 'next', title: 'Next step', question: 'What to do next?' };
  const n = a.next;
  if (!n) return { ...base, muted: true, lines: [['Nothing can be proposed: the agreement text is incomplete.']] };
  const ring = n.ring ? `, ring ${istStamp(str(n.ring))}` : '';
  return {
    ...base,
    lines: [[ACTION_TEXT[str(n.action)] ?? str(n.action)], [`Reminder: ${REMINDER_TEXT[str(n.reminder)] ?? str(n.reminder)}${ring}.`]],
  };
}

export type Shown = { text: string } | { ids: string[] } | { person: string };
export type DiffRow = { key: string; group: Group; label: string; from: Shown; to: Shown };

function shown(key: string, value: unknown, names: Map<string, string>): Shown {
  if (RECORD_FIELDS.has(key) && value) return { ids: Array.isArray(value) ? value.map(String) : [String(value)] };
  if (value === null || value === undefined) return { text: 'none' };
  if (key === 'owner') return names.has(String(value)) ? { person: String(value) } : { text: String(value) };
  if (typeof value === 'boolean') return { text: value ? 'yes' : 'no' };
  if (typeof value === 'number') {
    if (AMOUNT.has(key)) return { text: inr(value) };
    if (key === 'bps') return { text: `${percent(value)} (${value} bps)` };
    return { text: String(value) };
  }
  if (Array.isArray(value)) return { text: value.length ? value.join(', ') : 'none' };
  if (typeof value === 'string') {
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[+-]\d{2}:\d{2}$/.test(value)) return { text: istStamp(value) };
    if (key === 'action') return { text: (ACTION_TEXT[value] ?? value).split('.')[0] };
    return { text: value };
  }
  return { text: JSON.stringify(value) };
}

/** Changes between two answers of one task, field by field. */
export function diffRows(before: Answer, now: Answer, names: Map<string, string>): DiffRow[] {
  const rows: DiffRow[] = [];
  for (const g of GROUPS) {
    const a = flatten(before[g] ?? null);
    const b = flatten(now[g] ?? null);
    for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
      if (JSON.stringify(a[key]) === JSON.stringify(b[key])) continue;
      const leaf = key.split('.').pop() ?? key;
      rows.push({ key: `${g}.${key}`, group: g, label: FIELD_LABEL[leaf] ?? (key || 'All'), from: shown(leaf, a[key], names), to: shown(leaf, b[key], names) });
    }
  }
  return rows;
}

/**
 * The stop to compare with: the latest stop strictly earlier in time.
 * When several share that time, one the viewer could see is preferred.
 */
export function priorStop(stops: Question[], answers: Map<string, Answer>, id: string): Question | undefined {
  const now = stops.find((s) => s.id === id);
  if (!now) return undefined;
  const earlier = stops.filter((s) => Date.parse(s.at) < Date.parse(now.at));
  if (!earlier.length) return undefined;
  const last = Date.parse(earlier[earlier.length - 1].at);
  const tied = earlier.filter((s) => Date.parse(s.at) === last);
  return tied.filter((s) => hasAccess(answers.get(s.id))).at(-1) ?? tied.at(-1);
}

export type ChargeBar = { name: string; value: number };
export type ClaimBar = { name: string; percent: number; supplier: boolean; ids: string[]; relation: Claim['relation'] };

export function chargesOf(a: Answer): ChargeBar[] {
  const bars: ChargeBar[] = [];
  if (a.agreement) {
    bars.push({ name: 'Original', value: Number(a.agreement.original) }, { name: 'Current', value: Number(a.agreement.current) });
  }
  if (a.price) bars.push({ name: 'Offer', value: Number(a.price.annual) }, { name: 'Year one', value: Number(a.price.year_one) });
  return bars;
}

/** One bar per distinct claimed percentage and sender kind. */
export function claimBars(claims: Claim[]): ClaimBar[] {
  const groups = new Map<string, ClaimBar>();
  for (const c of claims) {
    const key = `${c.from_supplier}:${c.percent}`;
    const hit = groups.get(key);
    if (hit) hit.ids.push(c.id);
    else groups.set(key, { name: `${c.percent}% ${c.from_supplier ? 'supplier' : 'other'}`, percent: c.percent, supplier: c.from_supplier, ids: [c.id], relation: c.relation });
  }
  return [...groups.values()];
}

export type Verdict = { tone: 'good' | 'bad' | 'warn'; head: string; rest: Line };

/** One line that answers the question: reserved or not, who must act, by when. */
export function verdictOf(a: Answer): Verdict {
  const f = a.followup;
  const t = a.agreement;
  if (!f || !t) return { tone: 'warn', head: 'Cannot say whether the buses are reserved.', rest: ['The agreement gives no booking desk, schedule code or cut-off.'] };
  const owner = { person: str(f.owner) };
  const desk = str(t.desk);
  if (f.receipt) {
    const how = f.state === 'late' ? 'after the promise was due' : 'in time';
    return { tone: 'good', head: 'Reserved.', rest: [`A valid HOLD request reached ${desk} (mail `, { id: str(f.receipt) }, `), ${how}.`] };
  }
  const cutoff = str(t.cutoff);
  const by = cutoff ? `${istClock(cutoff)} IST` : 'the cut-off';
  switch (str(a.next?.action)) {
    case 'request_hold':
      return { tone: 'bad', head: 'Not reserved.', rest: [owner, ` must send the HOLD request to the booking desk before ${by}.`] };
    case 'escalate':
      return { tone: 'bad', head: 'Not reserved.', rest: [`The cut-off ${istStamp(cutoff)} has passed without a valid request. Escalate it and do not say the buses are secured.`] };
    case 'pause_contact':
      return { tone: 'bad', head: 'Not reserved.', rest: ['The VP paused supplier contact. ', owner, ' must resolve the pause internally.'] };
    case 'review_price':
      return { tone: 'warn', head: 'Not reserved yet.', rest: [`Both approvals are in. Review the price, then `, owner, ` can request the hold before ${by}.`] };
    default:
      return { tone: 'bad', head: 'Not reserved.', rest: [owner, ` owns the follow-up; the cut-off is ${by}.`] };
  }
}

export type ClaimRow = { key: string; by: string; percent: number; supplier: boolean; table: string; ids: string[]; reasons: string[]; relation: Claim['relation']; real: number };

/** Claims with the same sender and percentage, merged into one row. */
export function claimRows(claims: Claim[]): ClaimRow[] {
  const rows = new Map<string, ClaimRow>();
  for (const c of claims) {
    const key = `${c.by}|${c.percent}`;
    const hit = rows.get(key);
    if (hit) {
      hit.ids.push(c.id);
      if (c.reason && !hit.reasons.includes(c.reason)) hit.reasons.push(c.reason);
    } else {
      rows.set(key, { key, by: c.by, percent: c.percent, supplier: c.from_supplier, table: c.table, ids: [c.id], reasons: c.reason ? [c.reason] : [], relation: c.relation, real: c.computed_percent });
    }
  }
  return [...rows.values()];
}

const TABLE_WORD: Record<string, [string, string]> = {
  documents: ['document', 'documents'],
  mail: ['mail', 'mails'],
  signoffs: ['sign-off', 'sign-offs'],
  handoffs: ['handoff', 'handoffs'],
  chat: ['chat message', 'chat messages'],
  policy: ['policy', 'policies'],
  reminders: ['reminder', 'reminders'],
};

export function tableWord(table: string): string {
  return (TABLE_WORD[table] ?? [table, table])[0];
}

const NOT_FROM_SUPPLIER = "carries the chosen quote but is not a received mail from the agreement's supplier sender";

export type RejectedGroup = { key: string; table: string; reason: string; label: string; items: Rejected[] };

/** Rejected records with the same table and reason, as one row with a plain-words label. */
export function rejectedGroups(items: readonly Rejected[]): RejectedGroup[] {
  const groups = new Map<string, RejectedGroup>();
  for (const r of items) {
    const reason = humanTimes(r.reason);
    const key = `${r.table}|${reason}`;
    const hit = groups.get(key);
    if (hit) hit.items.push(r);
    else groups.set(key, { key, table: r.table, reason, label: '', items: [r] });
  }
  for (const g of groups.values()) {
    const [one, many] = TABLE_WORD[g.table] ?? [g.table, g.table];
    const n = g.items.length;
    const raw = g.items[0].reason;
    g.label =
      raw === NOT_FROM_SUPPLIER
        ? `${n} ${n === 1 ? one : many} ${n === 1 ? 'carries' : 'carry'} the chosen quote but ${n === 1 ? 'was' : 'were'} not received from the supplier's address`
        : n === 1
          ? `${capital(one)}: ${g.reason}`
          : `${n} ${many}: ${g.reason}`;
  }
  return [...groups.values()];
}

function capital(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
