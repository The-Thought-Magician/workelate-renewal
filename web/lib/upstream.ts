import 'server-only';

type Result = { status: number; body: unknown };

/** Calls the Python API from the server; one retry on a network error or a 5xx. */
export async function callApi(path: string, init: { method: 'GET' | 'POST'; body?: unknown; chatKey?: boolean }): Promise<Result> {
  const base = process.env.RENEWAL_API_URL;
  if (!base) return { status: 500, body: { error: 'RENEWAL_API_URL is not set' } };
  const headers: Record<string, string> = { 'content-type': 'application/json' };
  if (init.chatKey) {
    const key = process.env.RENEWAL_CHAT_KEY;
    if (!key) return { status: 500, body: { error: 'RENEWAL_CHAT_KEY is not set' } };
    headers['X-Renewal-Key'] = key;
  }
  let last: Result = { status: 502, body: { error: 'upstream unavailable' } };
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const res = await fetch(base.replace(/\/+$/, '') + path, {
        method: init.method,
        headers,
        body: init.body === undefined ? undefined : JSON.stringify(init.body),
        cache: 'no-store',
        signal: AbortSignal.timeout(25000),
      });
      const text = await res.text();
      let body: unknown;
      try {
        body = JSON.parse(text);
      } catch {
        body = { error: 'bad reply from upstream' };
      }
      last = { status: res.status, body };
      if (res.status < 500) break;
    } catch {
      last = { status: 502, body: { error: 'upstream unavailable' } };
    }
  }
  if (last.status >= 500) return { status: 502, body: { error: 'upstream failed' } };
  return last;
}

export const SIZES = ['1000', '10000'];
export const ID = /^[A-Za-z0-9_-]{1,64}$/;
