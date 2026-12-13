import { CircleAlert, Lock } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

export const dynamic = 'force-dynamic';

export default async function Login({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { error } = await searchParams;
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-sm flex-col justify-center gap-6 p-6">
      <div className="flex items-center gap-2">
        <Lock className="size-5 text-primary" aria-hidden="true" />
        <h1 className="m-0 text-xl font-semibold">Renewal view</h1>
      </div>
      <form method="post" action="/api/login" className="flex flex-col gap-3 rounded-lg border bg-card p-5 shadow-xs">
        <label htmlFor="password" className="text-sm font-medium">Password</label>
        <Input id="password" name="password" type="password" autoComplete="current-password" required autoFocus aria-invalid={error ? true : undefined} aria-describedby={error ? 'login-error' : undefined} />
        {error ? (
          <p id="login-error" role="alert" className="m-0 flex items-center gap-1.5 text-sm text-bad">
            <CircleAlert className="size-4" aria-hidden="true" />
            Wrong password.
          </p>
        ) : null}
        <Button type="submit">Sign in</Button>
      </form>
    </main>
  );
}
