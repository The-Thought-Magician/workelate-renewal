import { describe, expect, it } from 'vitest';
import { humanTimes, inr, istStamp } from '@/lib/format';
import { rejectedGroups, verdictOf } from '@/lib/answer';
import { claimDots, waterfallOf } from '@/lib/story';
import { axisOf, pack } from '@/lib/timeline';
import { ANSWERS, QUESTIONS } from './fixtures';

describe('format', () => {
  it('groups rupees the Indian way', () => {
    expect(inr(5280000)).toBe('52,80,000');
    expect(inr(999)).toBe('999');
    expect(inr(100000)).toBe('1,00,000');
  });

  it('writes IST stamps and replaces ISO times in a sentence', () => {
    expect(istStamp('2026-12-14T16:12+05:30')).toBe('14 Dec 16:12 IST');
    expect(humanTimes('rider not yet in effect (effective 2027-01-01T01:20+05:30)')).toBe('rider not yet in effect (effective 1 Jan 2027 01:20 IST)');
  });
});

describe('answer helpers', () => {
  it('words the verdict from the follow-up and next action', () => {
    const v = verdictOf(ANSWERS.x29e267e6f08b);
    expect(v).toMatchObject({ tone: 'bad', head: 'Not reserved.' });
    const done = verdictOf({ ...ANSWERS.x29e267e6f08b, followup: { ...ANSWERS.x29e267e6f08b.followup, receipt: 'x1621e74b446a', state: 'late' } });
    expect(done).toMatchObject({ tone: 'good', head: 'Reserved.' });
  });

  it('merges equal claims of one sender and measures the gap to the real rate', () => {
    const dots = claimDots(ANSWERS.x29e267e6f08b.evidence?.claims ?? [], 10);
    expect(dots).toHaveLength(3);
    const eight = dots.find((d) => d.percent === 8);
    expect(eight?.ids).toEqual(['x644f190f879f', 'x9ddeff7899ad']);
    expect(eight?.gap).toBe(-2);
    expect(eight?.reasons).toEqual(['leaves out the mandatory Dispatch line']);
    expect(dots[dots.length - 1].supplier).toBe(false);
  });

  it('walks the price from the original charge to year one, all from the answer', () => {
    const steps = waterfallOf(ANSWERS.x29e267e6f08b).map((s) => [s.key, s.value]);
    expect(steps).toEqual([['original', 4800000], ['riders', 480000], ['current', 5280000], ['increase', 528000], ['offer', 5808000], ['mobilisation', 120000], ['year', 5928000]]);
    expect(waterfallOf({ ...ANSWERS.x29e267e6f08b, price: null }).map((s) => s.key)).toEqual(['original', 'riders', 'current']);
  });

  it('groups rejected mails that share a reason', () => {
    const reason = "carries the chosen quote but is not a received mail from the agreement's supplier sender";
    const groups = rejectedGroups(['xa', 'xb', 'xc'].map((id) => ({ id, table: 'mail', reason })));
    expect(groups).toHaveLength(1);
    expect(groups[0].label).toBe("3 mails carry the chosen quote but were not received from the supplier's address");
    expect(QUESTIONS.length).toBeGreaterThan(0);
  });
});

describe('timeline helpers', () => {
  const stops = [
    { id: 'a', at: '2026-12-14T16:12+05:30', viewer: 'v', name: null, allowed: true },
    { id: 'b', at: '2026-12-14T16:48+05:30', viewer: 'v', name: null, allowed: true },
  ];

  it('fits the axis to the records near the stops and ends half an hour after the cut-off', () => {
    const rec = (at: string) => ({ id: at, table: 'mail', lane: 'supplier' as const, at, kind: 'x', summary: '', visible: true, why: null });
    const records = [rec('2026-12-14T12:55+05:30'), rec('2026-12-14T15:02+05:30'), rec('2026-12-14T16:01+05:30')];
    const axis = axisOf(stops, '2026-12-14T15:30+05:30', '2026-12-14T17:00+05:30', records);
    expect(new Date(axis.start).toISOString()).toBe('2026-12-14T09:30:00.000Z');
    expect(new Date(axis.end).toISOString()).toBe('2026-12-14T12:00:00.000Z');
    expect(axis.ticks).toHaveLength(3);
    const late = axisOf(stops, '2026-12-14T15:30+05:30', '2026-12-14T17:00+05:30', [rec('2026-12-14T16:01+05:30')]);
    expect(new Date(late.start).toISOString()).toBe('2026-12-14T09:30:00.000Z');
  });

  it('puts crowded items into extra rows', () => {
    const axis = axisOf(stops, null, null);
    const items = ['2026-12-14T16:12+05:30', '2026-12-14T16:13+05:30', '2026-12-14T17:30+05:30'].map((at, i) => ({ item: i, at: Date.parse(at) }));
    const { placed, rows } = pack(items, axis, 600, 30);
    expect(rows).toBe(2);
    expect(placed.map((p) => p.row)).toEqual([0, 1, 0]);
  });
});
