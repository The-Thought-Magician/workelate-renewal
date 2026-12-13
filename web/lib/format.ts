/** INR with Indian digit grouping, e.g. 5280000 becomes 52,80,000. */
export function inr(amount: number): string {
  const digits = String(Math.abs(Math.trunc(amount)));
  let head = digits.slice(0, -3);
  const tail = digits.slice(-3);
  const groups: string[] = [];
  while (head.length > 2) {
    groups.unshift(head.slice(-2));
    head = head.slice(0, -2);
  }
  if (head) groups.unshift(head);
  return (amount < 0 ? '-' : '') + [...groups, tail].join(',');
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const parts = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Kolkata',
  day: 'numeric',
  month: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

function ist(iso: string): { day: string; month: number; time: string } {
  const p = Object.fromEntries(parts.formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return { day: String(Number(p.day)), month: Number(p.month), time: `${p.hour}:${p.minute}` };
}

/** "14 Dec 16:12 IST" */
export function istStamp(iso: string): string {
  const t = ist(iso);
  return `${t.day} ${MONTHS[t.month - 1]} ${t.time} IST`;
}

/** "16:12" for clock buttons. */
export function istClock(iso: string): string {
  return ist(iso).time;
}

export const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[+-]\d{2}:\d{2}$/;
export const ID_LIKE = /^x[0-9a-f]{12}$/;

export function percent(bps: number): string {
  return `${(bps / 100).toLocaleString('en-IN', { maximumFractionDigits: 2 })}%`;
}

export function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v);
}

/** Flat map of dotted path to value, for comparing two answers. */
export function flatten(value: unknown, prefix = '', out: Record<string, unknown> = {}): Record<string, unknown> {
  if (isRecord(value)) {
    for (const [k, v] of Object.entries(value)) flatten(v, prefix ? `${prefix}.${k}` : k, out);
  } else {
    out[prefix] = value;
  }
  return out;
}

/** "1 Jan 2027 01:20 IST" */
export function istFull(iso: string): string {
  const year = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', year: 'numeric' }).format(new Date(iso));
  const t = ist(iso);
  return `${t.day} ${MONTHS[t.month - 1]} ${year} ${t.time} IST`;
}

const ISO_IN_TEXT = /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[+-]\d{2}:\d{2}/g;

/** Replaces every ISO time inside a sentence with an IST stamp. */
export function humanTimes(text: string): string {
  return text.replace(ISO_IN_TEXT, (m) => istFull(m));
}
