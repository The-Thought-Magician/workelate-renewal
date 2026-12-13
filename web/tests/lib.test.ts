import { describe, expect, it } from 'vitest';
import { humanTimes, inr, istStamp } from '@/lib/format';
import { claimRows, rejectedGroups, verdictOf } from '@/lib/answer';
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

  it('merges equal claims of one sender', () => {
    const rows = claimRows(ANSWERS.x29e267e6f08b.evidence?.claims ?? []);
    expect(rows).toHaveLength(3);
    expect(rows.find((r) => r.percent === 8)?.ids).toEqual(['x644f190f879f', 'x9ddeff7899ad']);
  });

  it('groups rejected mails that share a reason', () => {
    const reason = "carries the chosen quote but is not a received mail from the agreement's supplier sender";
    const groups = rejectedGroups(['xa', 'xb', 'xc'].map((id) => ({ id, table: 'mail', reason })));
    expect(groups).toHaveLength(1);
    expect(groups[0].label).toBe("3 mails carry the chosen quote but were not received from the supplier's address");
    expect(QUESTIONS.length).toBeGreaterThan(0);
  });
});
