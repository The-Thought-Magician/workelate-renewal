import { NextResponse } from 'next/server';
import { COOKIE } from '@/lib/session';

export const dynamic = 'force-dynamic';

export async function POST() {
  const res = new NextResponse(null, { status: 303, headers: { Location: '/login' } });
  res.cookies.set(COOKIE, '', { httpOnly: true, secure: true, sameSite: 'strict', path: '/', maxAge: 0 });
  return res;
}
