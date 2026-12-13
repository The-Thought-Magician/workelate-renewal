import { NextRequest, NextResponse } from 'next/server';
import { callApi, ID, SIZES } from '@/lib/upstream';

export const dynamic = 'force-dynamic';
export const maxDuration = 30;

export async function POST(request: NextRequest) {
  const body = await request.json().catch(() => null);
  if (!body || !SIZES.includes(body.size) || typeof body.question !== 'string' || !ID.test(body.question)) {
    return NextResponse.json({ error: 'bad request' }, { status: 400 });
  }
  const out = await callApi('/answer', { method: 'POST', body: { size: body.size, question: body.question } });
  return NextResponse.json(out.body, { status: out.status });
}
