import { describe, expect, it } from 'vitest';
import { humanTimes, inr, istStamp } from '@/lib/format';
import { defaultStop, rejectedById, rejectedGroups, rejectionOf, verdictOf } from '@/lib/answer';
import { claimDots, waterfallOf } from '@/lib/story';
import { rolesOf } from '@/lib/role';
import { placeOf } from '@/lib/tasks';
import { axisOf, centredLeft, labelWidth, pack, placeLabels } from '@/lib/timeline';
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

  it('fits the axis to the records near the stops and ends a quarter hour after the cut-off', () => {
    const rec = (at: string) => ({ id: at, table: 'mail', lane: 'supplier' as const, at, kind: 'x', summary: '', visible: true, why: null });
    const records = [rec('2026-12-14T12:55+05:30'), rec('2026-12-14T15:02+05:30'), rec('2026-12-14T16:01+05:30')];
    const axis = axisOf(stops, '2026-12-14T15:30+05:30', '2026-12-14T17:00+05:30', records);
    expect(new Date(axis.start).toISOString()).toBe('2026-12-14T09:30:00.000Z');
    expect(new Date(axis.end).toISOString()).toBe('2026-12-14T11:45:00.000Z');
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

describe('label layout', () => {
  it('stacks two labels that would touch on separate rows', () => {
    const w = labelWidth('Promise due 16:15');
    const { boxes, rows } = placeLabels([{ key: 'p', at: 700, w }, { key: 'c', at: 800, w: labelWidth('Cut-off 16:45') }], 1000);
    expect(rows).toBe(2);
    expect(boxes.map((b) => b.row).sort()).toEqual([0, 1]);
  });

  it('keeps one row when labels are far apart and flips left near the right end', () => {
    const { boxes, rows } = placeLabels([{ key: 'a', at: 100, w: 100 }, { key: 'b', at: 950, w: 100 }], 1000);
    expect(rows).toBe(1);
    const b = boxes.find((x) => x.key === 'b')!;
    expect(b.left + 100).toBeLessThanOrEqual(1000);
    expect(b.left).toBeLessThan(950);
  });

  it('never lets a label or tick leave the box', () => {
    expect(centredLeft(1000, 40, 1000)).toBe(960);
    expect(centredLeft(0, 40, 1000)).toBe(0);
    const { boxes } = placeLabels([{ key: 'a', at: 5, w: 150 }], 100);
    expect(boxes[0].left).toBe(0);
  });

  it('keeps stop chips inside both ends when an edge margin is given', () => {
    const axis = axisOf([{ id: 'a', at: '2026-12-14T16:12+05:30', viewer: 'v', name: null, allowed: true }], null, null);
    const { placed } = pack([{ item: 0, at: axis.start }, { item: 1, at: axis.end }], axis, 600, 30, 42);
    expect(placed[0].x).toBeCloseTo(7);
    expect(placed[1].x).toBeCloseTo(93);
  });
});

describe('default stop', () => {
  const rows = QUESTIONS.slice(0, 2);
  const [open, shut] = [ANSWERS[Object.keys(ANSWERS)[0]] ?? Object.values(ANSWERS)[0], { ...Object.values(ANSWERS)[0], agreement: null, price: null, approval: null, followup: null, next: null }];
  it('picks the first stop whose asker has access', () => {
    expect(defaultStop(rows, new Map([[rows[0].id, shut], [rows[1].id, open]]))).toBe(rows[1].id);
    expect(defaultStop(rows, new Map([[rows[0].id, open], [rows[1].id, shut]]))).toBe(rows[0].id);
  });
  it('waits while an earlier answer is unknown, and falls back to the first stop', () => {
    expect(defaultStop(rows, new Map([[rows[1].id, open]]))).toBeUndefined();
    expect(defaultStop(rows, new Map([[rows[0].id, shut], [rows[1].id, shut]]))).toBe(rows[0].id);
  });
});

describe('task title', () => {
  it('shows a lot code a person can read and hides a generated lot ID', () => {
    expect(placeOf({ lot: 'PN-N12', city: 'Pune', desk: null, org: 'TW' })).toBe('PN-N12 · Pune');
    expect(placeOf({ lot: 'lotfba62bd77c8c', city: 'Surat', desk: null, org: 'TW' })).toBe('Surat');
  });
});

describe('rejected records', () => {
  it('words the engine reason and marks only the field it names', () => {
    const bounced = rejectionOf({ id: 'x', table: 'mail', reason: 'hold mail not delivered (bounced)' });
    expect(bounced.banner).toBe('Rejected: the HOLD mail was not delivered (bounced), so it does not count.');
    expect(bounced.fields).toEqual(['delivery']);
    expect(rejectionOf({ id: 'x', table: 'mail', reason: 'wrong desk' }).fields).toEqual(['to']);
    expect(rejectionOf({ id: 'x', table: 'signoffs', reason: 'superseded by a later sign-off by the same officer' }).fields).toEqual([]);
  });

  it('lists every rejected record of an answer by ID', () => {
    const map = rejectedById({ evidence: { support: {}, claims: [], rejected: { followup: [{ id: 'a', table: 'mail', reason: 'wrong desk' }], price: [{ id: 'b', table: 'documents', reason: 'other lot' }] } } } as never);
    expect([...map.keys()].sort()).toEqual(['a', 'b']);
    expect(rejectedById(null).size).toBe(0);
  });
});

describe('record roles', () => {
  const rec = (id: string, role: 'used' | 'rejected' | 'other' | null) => ({ id, table: 'mail', lane: 'supplier' as const, at: '2026-12-14T16:00+05:30', kind: 'x', summary: '', visible: role !== null, why: null, role });
  it('takes the answer lists first and the API role for the rest', () => {
    const answer = { evidence: { support: { price: ['u'] }, claims: [], rejected: { followup: [{ id: 'r', table: 'mail', reason: 'wrong desk' }] } } } as never;
    const roles = rolesOf(answer, [rec('u', 'other'), rec('r', 'other'), rec('o', 'other'), rec('h', null)]);
    expect(roles.get('u')).toBe('used');
    expect(roles.get('r')).toBe('rejected');
    expect(roles.get('o')).toBe('other');
    expect(roles.has('h')).toBe(false);
  });
});
