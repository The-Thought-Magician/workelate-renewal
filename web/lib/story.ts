import { diffRows, hasAccess, str, who } from './answer';
import { flatten, inr, percent } from './format';
import type { Answer, Claim } from './types';

export type Change = { key: string; label: string; from: string; to: string };

const ACTION_SHORT: Record<string, string> = {
  closed: 'closed',
  escalate: 'escalate',
  pause_contact: 'pause contact',
  review_price: 'review price',
  request_hold: 'request hold',
};

function field(a: Answer | null, path: string): unknown {
  return a ? flatten(a)[path] : undefined;
}

/** The headline changes between two answers: owner, increase, reservation, state, action and clearance. */
export function headlineChanges(before: Answer | null, now: Answer, names: Map<string, string>): Change[] {
  if (!before || !hasAccess(before) || !hasAccess(now)) return [];
  const out: Change[] = [];
  const differs = (path: string) => JSON.stringify(field(before, path)) !== JSON.stringify(field(now, path));
  const text = (path: string, a: Answer) => {
    const v = field(a, path);
    return v === null || v === undefined ? 'none' : String(v);
  };
  if (differs('followup.owner')) out.push({ key: 'owner', label: 'Owner', from: who(text('followup.owner', before), names), to: who(text('followup.owner', now), names) });
  if (differs('price.bps')) out.push({ key: 'bps', label: 'Increase', from: `${text('price.bps', before)} bps`, to: `${text('price.bps', now)} bps` });
  if (differs('price.annual')) out.push({ key: 'annual', label: 'Offer', from: inr(Number(field(before, 'price.annual') ?? 0)), to: inr(Number(field(now, 'price.annual') ?? 0)) });
  if (differs('followup.receipt')) {
    out.push({ key: 'receipt', label: 'HOLD request', from: field(before, 'followup.receipt') ? 'delivered' : 'not delivered', to: field(now, 'followup.receipt') ? 'delivered' : 'not delivered' });
  }
  if (differs('followup.state')) out.push({ key: 'state', label: 'Follow-up', from: text('followup.state', before), to: text('followup.state', now) });
  if (differs('approval.cleared')) out.push({ key: 'cleared', label: 'Approvals', from: before.approval?.cleared ? 'cleared' : 'not cleared', to: now.approval?.cleared ? 'cleared' : 'not cleared' });
  if (differs('approval.paused')) out.push({ key: 'paused', label: 'Supplier contact', from: before.approval?.paused ? 'paused' : 'open', to: now.approval?.paused ? 'paused' : 'open' });
  if (differs('next.action')) out.push({ key: 'action', label: 'Next step', from: ACTION_SHORT[str(field(before, 'next.action'))] ?? text('next.action', before), to: ACTION_SHORT[str(field(now, 'next.action'))] ?? text('next.action', now) });
  return out;
}

export function changeCount(before: Answer | null, now: Answer, names: Map<string, string>): number {
  return before && hasAccess(before) && hasAccess(now) ? diffRows(before, now, names).length : 0;
}

export type Step = { key: string; label: string; value: number; kind: 'total' | 'delta'; from: number; to: number; note?: string };

/** The price walk from the original charge to the year-one total, every step taken from the answer. */
export function waterfallOf(a: Answer): Step[] {
  const t = a.agreement;
  if (!t) return [];
  const original = Number(t.original);
  const current = Number(t.current);
  const steps: Step[] = [{ key: 'original', label: 'Original', value: original, kind: 'total', from: 0, to: original }];
  steps.push({ key: 'riders', label: 'Riders', value: current - original, kind: 'delta', from: original, to: current });
  steps.push({ key: 'current', label: 'Current', value: current, kind: 'total', from: 0, to: current });
  const p = a.price;
  if (p) {
    const annual = Number(p.annual);
    const yearOne = Number(p.year_one);
    steps.push({ key: 'increase', label: 'Increase', value: Number(p.increase), kind: 'delta', from: current, to: annual, note: percent(Number(p.bps)) });
    steps.push({ key: 'offer', label: 'Offer', value: annual, kind: 'total', from: 0, to: annual });
    steps.push({ key: 'mobilisation', label: 'Mobilisation, once', value: yearOne - annual, kind: 'delta', from: annual, to: yearOne });
    steps.push({ key: 'year', label: 'Year one', value: yearOne, kind: 'total', from: 0, to: yearOne });
  }
  return steps;
}

export type ClaimDot = { key: string; by: string; percent: number; supplier: boolean; ids: string[]; reasons: string[]; gap: number };

/** One dot per sender and percentage, with its gap to the real rate in percentage points. */
export function claimDots(claims: readonly Claim[], real: number | null): ClaimDot[] {
  const dots = new Map<string, ClaimDot>();
  for (const c of claims) {
    const key = `${c.by}|${c.percent}`;
    const hit = dots.get(key);
    const reference = real ?? c.computed_percent;
    if (hit) {
      hit.ids.push(c.id);
      if (c.reason && !hit.reasons.includes(c.reason)) hit.reasons.push(c.reason);
    } else {
      dots.set(key, { key, by: c.by, percent: c.percent, supplier: c.from_supplier, ids: [c.id], reasons: c.reason ? [c.reason] : [], gap: Math.round((c.percent - reference) * 100) / 100 });
    }
  }
  return [...dots.values()].sort((a, b) => Number(b.supplier) - Number(a.supplier) || b.percent - a.percent);
}
