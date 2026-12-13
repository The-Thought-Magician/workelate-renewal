export const dynamic = 'force-dynamic';

export default async function Login({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { error } = await searchParams;
  return (
    <main className="narrow">
      <h1>Renewal view</h1>
      <form method="post" action="/api/login" className="stack">
        <label htmlFor="password">Password</label>
        <input id="password" name="password" type="password" autoComplete="current-password" required autoFocus />
        {error ? <p role="alert" className="bad">Wrong password.</p> : null}
        <button type="submit">Sign in</button>
      </form>
    </main>
  );
}
