import { NextRequest, NextResponse } from 'next/server';
import { COOKIE, MAX_AGE_S, makeToken, samePassword } from '@/lib/session';

export const dynamic = 'force-dynamic';

function go(path: string) {
  return new NextResponse(null, { status: 303, headers: { Location: path } });
}

export async function POST(request: NextRequest) {
  const expected = process.env.VIEW_PASSWORD;
  const secret = process.env.SESSION_SECRET;
  const form = await request.formData().catch(() => null);
  const given = form?.get('password');
  if (!expected || !secret || typeof given !== 'string' || !samePassword(given, expected)) {
    return go('/login?error=1');
  }
  const res = go('/');
  res.cookies.set(COOKIE, makeToken(secret), {
    httpOnly: true,
    secure: true,
    sameSite: 'strict',
    path: '/',
    maxAge: MAX_AGE_S,
  });
  return res;
}
