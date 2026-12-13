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

/** From the earliest record within three hours before the first stop (never later than half an hour before the promise) to a quarter hour after the last stop or cut-off. */
export function axisOf(stops: readonly TimelineStop[], promise: string | null, cutoff: string | null, records: readonly TimelineRecord[] = []): Axis {
  const times = stops.map((s) => ms(s.at));
  const first = times.length ? Math.min(...times) : promise ? ms(promise) : Date.now();
  const late = [...times, ...(cutoff ? [ms(cutoff)] : [])];
  const last = late.length ? Math.max(...late) : first;
  const end = ceilTo(last + QUARTER, QUARTER);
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

/** Left to right, each item goes into the first row where it clears the one before by `gap` pixels. `edge` keeps an item's centre that many pixels inside both ends. */
export function pack<T>(items: readonly { item: T; at: number }[], axis: Axis, width: number, gap: number, edge = 0): { placed: Placed<T>[]; rows: number } {
  const sorted = [...items].sort((a, b) => a.at - b.at);
  const edges: number[] = [];
  const placed = sorted.map(({ item, at }) => {
    const x = Math.min(Math.max((pct(at, axis) / 100) * width, Math.min(edge, width / 2)), Math.max(width - edge, width / 2));
    let row = edges.findIndex((e) => x - e >= gap);
    if (row < 0) row = edges.length;
    edges[row] = x;
    return { item, x: width > 0 ? (x / width) * 100 : 0, row };
  });
  return { placed, rows: Math.max(edges.length, 1) };
}

export type LabelBox = { key: string; left: number; row: number };

/** Pixel width a label needs, from its text. */
export const labelWidth = (text: string, perChar = 10, pad = 8): number => Math.ceil(text.length * perChar + pad);

/**
 * Lays out labels that point at a line `at` pixels from the left: after the line, or before it when there is no room on the right.
 * Every label stays inside 0..width, and labels that would touch move to the next row down.
 */
export function placeLabels(items: readonly { key: string; at: number; w: number }[], width: number, gap = 8): { boxes: LabelBox[]; rows: number } {
  const lefts = items.map((i) => {
    const after = i.at + gap;
    const left = after + i.w <= width ? after : i.at - gap - i.w;
    return { ...i, left: Math.min(Math.max(left, 0), Math.max(width - i.w, 0)) };
  });
  lefts.sort((a, b) => a.left - b.left);
  const ends: number[] = [];
  const boxes = lefts.map((i) => {
    let row = ends.findIndex((end) => i.left - end >= gap);
    if (row < 0) row = ends.length;
    ends[row] = i.left + i.w;
    return { key: i.key, left: i.left, row };
  });
  return { boxes, rows: Math.max(ends.length, 1) };
}

/** Left edge in pixels for a label centred on `at`, kept inside 0..width. */
export const centredLeft = (at: number, w: number, width: number): number => Math.min(Math.max(at - w / 2, 0), Math.max(width - w, 0));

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
