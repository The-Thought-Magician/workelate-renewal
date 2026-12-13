import { createHmac, createHash, timingSafeEqual } from 'node:crypto';

export const COOKIE = 'view_session';
export const MAX_AGE_S = 12 * 60 * 60;

function sign(expiry: string, secret: string): string {
  return createHmac('sha256', secret).update(expiry).digest('hex');
}

/** Cookie value: expiry (unix seconds) and its HMAC. */
export function makeToken(secret: string, now = Date.now()): string {
  const expiry = String(Math.floor(now / 1000) + MAX_AGE_S);
  return `${expiry}.${sign(expiry, secret)}`;
}

export function checkToken(token: string | undefined, secret: string | undefined, now = Date.now()): boolean {
  if (!token || !secret) return false;
  const [expiry, mac, extra] = token.split('.');
  if (!expiry || !mac || extra !== undefined || !/^\d+$/.test(expiry)) return false;
  const want = Buffer.from(sign(expiry, secret));
  const got = Buffer.from(mac);
  if (want.length !== got.length || !timingSafeEqual(want, got)) return false;
  return Number(expiry) * 1000 > now;
}

/** Constant-time password comparison; hashing first hides the length. */
export function samePassword(given: string, expected: string): boolean {
  const a = createHash('sha256').update(given).digest();
  const b = createHash('sha256').update(expected).digest();
  return timingSafeEqual(a, b);
}
