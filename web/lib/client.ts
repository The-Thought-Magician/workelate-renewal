export class SignedOut extends Error {}

/** Posts JSON to one of our own routes; a 401 sends the browser to the login page. */
export async function postJson<T>(url: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body), signal });
  return read<T>(res);
}

export async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  return read<T>(await fetch(url, { signal }));
}

async function read<T>(res: Response): Promise<T> {
  const data: unknown = await res.json().catch(() => ({}));
  const error = typeof data === 'object' && data !== null && 'error' in data ? String((data as { error: unknown }).error) : '';
  if (res.status === 401 && error === 'signed out') {
    window.location.href = '/login';
    throw new SignedOut('signed out');
  }
  if (!res.ok) {
    throw new Error(error || `request failed (${res.status})`);
  }
  return data as T;
}
