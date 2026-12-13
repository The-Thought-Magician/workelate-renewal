import { NextRequest, NextResponse } from 'next/server';
import { callApi, SIZES } from '@/lib/upstream';

export const dynamic = 'force-dynamic';
export const maxDuration = 30;

export async function GET(request: NextRequest) {
  const size = request.nextUrl.searchParams.get('size') ?? '';
  if (!SIZES.includes(size)) return NextResponse.json({ error: 'bad size' }, { status: 400 });
  const out = await callApi(`/questions?size=${size}`, { method: 'GET' });
  return NextResponse.json(out.body, { status: out.status });
}
