'use client';

import { type FormEvent, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Button } from '@/components/ui/button';

// The seeded demo customers (backend/app/seed.py). Shown so anyone trying the project can log in.
const DEMO_PASSWORD = 'voice-demo';
const DEMO_ACCOUNTS = [
  { email: 'priya@example.com', about: 'a laptop on its way' },
  { email: 'rahul@example.com', about: 'headphones delivered, a phone case not shipped' },
  { email: 'aisha@example.com', about: 'an old delivery and a cancelled order' },
];

const inputClass =
  'border-input bg-background focus-visible:ring-ring h-10 w-full rounded-md border px-3 text-sm outline-none focus-visible:ring-2';

export function LoginForm() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const response = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });
      if (response.ok) {
        router.replace('/');
        router.refresh();
        return;
      }
      setError(
        response.status === 401
          ? 'Wrong email or password.'
          : 'Something went wrong. Is the backend running?'
      );
    } catch {
      setError('Something went wrong. Is the backend running?');
    }
    setBusy(false);
  }

  function fillDemoAccount(demoEmail: string) {
    setEmail(demoEmail);
    setPassword(DEMO_PASSWORD);
    setError(null);
  }

  return (
    <div className="w-full max-w-sm">
      <h1 className="text-foreground text-xl font-semibold">Log in</h1>
      <p className="text-muted-foreground pt-1 text-sm">
        to talk to customer support about your orders.
      </p>

      <form onSubmit={onSubmit} className="flex flex-col gap-4 pt-6">
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          Email
          <input
            type="email"
            name="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className={inputClass}
          />
        </label>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          Password
          <input
            type="password"
            name="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className={inputClass}
          />
        </label>
        {error && (
          <p role="alert" className="text-destructive text-sm">
            {error}
          </p>
        )}
        <Button type="submit" size="lg" disabled={busy} className="rounded-full">
          {busy ? 'Logging in…' : 'Log in'}
        </Button>
      </form>

      <div className="border-border mt-8 rounded-lg border p-4 text-sm">
        <p className="font-medium">Demo accounts</p>
        <p className="text-muted-foreground pt-1">
          Password <code className="font-mono">{DEMO_PASSWORD}</code>. Click one to fill it in.
        </p>
        <ul className="flex flex-col gap-1 pt-3">
          {DEMO_ACCOUNTS.map((account) => (
            <li key={account.email}>
              <button
                type="button"
                onClick={() => fillDemoAccount(account.email)}
                className="hover:bg-muted w-full rounded-md px-2 py-1.5 text-left"
              >
                <span className="font-mono text-xs">{account.email}</span>
                <span className="text-muted-foreground block text-xs">{account.about}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
