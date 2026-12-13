import { NextRequest, NextResponse } from 'next/server';
import { callApi, ID, SIZES } from '@/lib/upstream';

export const dynamic = 'force-dynamic';
export const maxDuration = 60;

export async function POST(request: NextRequest) {
  const body = await request.json().catch(() => null);
  const ok =
    body &&
    SIZES.includes(body.size) &&
    typeof body.question === 'string' &&
    ID.test(body.question) &&
    typeof body.message === 'string' &&
    body.message.trim() !== '' &&
    body.message.length <= 2000;
  if (!ok) return NextResponse.json({ error: 'bad request' }, { status: 400 });
  const session = body.session && typeof body.session === 'object' ? body.session : {};
  const out = await callApi('/chat', {
    method: 'POST',
    chatKey: true,
    body: { size: body.size, question: body.question, message: body.message, session },
  });
  return NextResponse.json(out.body, { status: out.status });
}
