import { istClock } from './format';
import type { Lane, TimelineRecord, TimelineStop } from './types';

const HOUR = 3_600_000;
const HALF = HOUR / 2;
const IST_OFFSET = 19_800_000;

export const ms = (iso: string): number => Date.parse(iso);

const floorTo = (t: number, unit: number): number => Math.floor((t + IST_OFFSET) / unit) * unit - IST_OFFSET;
const ceilTo = (t: number, unit: number): number => Math.ceil((t + IST_OFFSET) / unit) * unit - IST_OFFSET;

export type Axis = { start: number; end: number; ticks: number[] };

const QUARTER = HOUR / 4;

/** From the earliest record within three hours before the first stop (never later than half an hour before the promise) to half an hour after the last stop or cut-off. */
export function axisOf(stops: readonly TimelineStop[], promise: string | null, cutoff: string | null, records: readonly TimelineRecord[] = []): Axis {
  const times = stops.map((s) => ms(s.at));
  const first = times.length ? Math.min(...times) : promise ? ms(promise) : Date.now();
  const late = [...times, ...(cutoff ? [ms(cutoff)] : [])];
  const last = late.length ? Math.max(...late) : first;
  const end = ceilTo(last + HALF, QUARTER);
  const near = records.map((r) => ms(r.at)).filter((t) => t >= first - 3 * HOUR && t <= end);
  let start = near.length ? floorTo(Math.min(...near), QUARTER) : floorTo(first - 2 * HOUR, HOUR);
  if (promise) start = Math.min(start, floorTo(ms(promise) - HALF, QUARTER));
  start = Math.min(start, first - HALF);
  const ticks: number[] = [];
  for (let t = ceilTo(start, HOUR); t <= end; t += HOUR) ticks.push(t);
  return { start, end: Math.max(end, start + 2 * HOUR), ticks };
}

export const pct = (t: number, axis: Axis): number => ((t - axis.start) / (axis.end - axis.start)) * 100;

export type Placed<T> = { item: T; x: number; row: number };

/** Left to right, each item goes into the first row where it clears the one before by `gap` pixels. */
export function pack<T>(items: readonly { item: T; at: number }[], axis: Axis, width: number, gap: number): { placed: Placed<T>[]; rows: number } {
  const sorted = [...items].sort((a, b) => a.at - b.at);
  const edges: number[] = [];
  const placed = sorted.map(({ item, at }) => {
    const x = (pct(at, axis) / 100) * width;
    let row = edges.findIndex((edge) => x - edge >= gap);
    if (row < 0) row = edges.length;
    edges[row] = x;
    return { item, x: pct(at, axis), row };
  });
  return { placed, rows: Math.max(edges.length, 1) };
}

export type Split = { inside: TimelineRecord[]; before: number; after: number };

export function splitLane(records: readonly TimelineRecord[], lane: Lane, axis: Axis): Split {
  const mine = records.filter((r) => r.lane === lane);
  const inside = mine.filter((r) => ms(r.at) >= axis.start && ms(r.at) <= axis.end);
  const before = mine.filter((r) => ms(r.at) < axis.start).length;
  return { inside, before, after: mine.length - inside.length - before };
}

export type Standing = 'visible' | 'future' | 'access' | 'not in force';

/** How one record stands at a stop: the API's answer for that stop, else a guess from the stop's time. */
export function standing(record: TimelineRecord, viewed: ReadonlyMap<string, TimelineRecord> | undefined, stopAt: string | undefined): Standing {
  const known = viewed?.get(record.id);
  if (known) return known.why ?? 'visible';
  return stopAt && ms(record.at) > ms(stopAt) ? 'future' : 'visible';
}

export const LANE_LABEL: Record<Lane, string> = { supplier: 'Supplier', approvals: 'Approvals', followup: 'Follow-up', reminders: 'Reminders' };

export function stopLabel(stop: TimelineStop, names: ReadonlyMap<string, string>): string {
  return `${istClock(stop.at)} IST, asked by ${stop.name ?? names.get(stop.viewer) ?? stop.viewer}`;
}

export function tickLabel(t: number): string {
  return istClock(new Date(t).toISOString());
}
