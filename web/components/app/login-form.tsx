'use client';

import { type FormEvent, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  ArrowRightIcon,
  CircleNotchIcon,
  EyeIcon,
  EyeSlashIcon,
  WarningCircleIcon,
} from '@phosphor-icons/react';
import { Button } from '@/components/ui/button';
import { initials } from '@/lib/format';
import { cn } from '@/lib/shadcn/utils';

// The seeded demo customers (backend/app/seed.py). Shown so anyone trying the project can log in.
const DEMO_PASSWORD = 'voice-demo';
const DEMO_ACCOUNTS = [
  { name: 'Priya Sharma', email: 'priya@example.com', about: 'Laptop on its way' },
  { name: 'Rahul Verma', email: 'rahul@example.com', about: 'Delivered, plus one not shipped' },
  { name: 'Aisha Khan', email: 'aisha@example.com', about: 'Old delivery, one cancelled' },
];

// How long sign-in keeps trying while the backend wakes up, and how often.
const WAKE_TIMEOUT_MS = 90_000;
const WAKE_RETRY_MS = 3_000;

const inputClass = cn(
  'bg-card text-foreground placeholder:text-muted-foreground/70 h-11 w-full rounded-lg border px-3.5 text-[15px] shadow-xs outline-none transition',
  'border-input hover:border-foreground/25 focus-visible:border-primary focus-visible:ring-primary/15 focus-visible:ring-4',
  'aria-invalid:border-destructive aria-invalid:focus-visible:ring-destructive/15'
);

export function LoginForm() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [waking, setWaking] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    // The hosted backend sleeps when nobody uses it, and answers 502/503/504 while it starts
    // again. Keep trying for a while instead of failing the first time.
    const giveUpAt = Date.now() + WAKE_TIMEOUT_MS;
    let status = 0;
    while (true) {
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
        status = response.status;
      } catch {
        status = 0;
      }
      const backendAsleep = status === 0 || status === 502 || status === 503 || status === 504;
      if (!backendAsleep || Date.now() > giveUpAt) break;
      setWaking(true);
      await new Promise((resolve) => setTimeout(resolve, WAKE_RETRY_MS));
    }
    setError(
      status === 401
        ? 'That email and password don’t match an account.'
        : 'We couldn’t sign you in just now. Please try again.'
    );
    setWaking(false);
    setBusy(false);
  }

  function fillDemoAccount(demoEmail: string) {
    setEmail(demoEmail);
    setPassword(DEMO_PASSWORD);
    setError(null);
  }

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-foreground text-[28px] leading-tight font-semibold tracking-tight">
          Sign in to get help
        </h1>
        <p className="text-muted-foreground pt-2 text-[15px] leading-relaxed">
          Talk to our support assistant about your orders, deliveries and tracking.
        </p>
      </div>

      <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate={false}>
        <div className="flex flex-col gap-2">
          <label htmlFor="email" className="text-foreground text-sm font-medium">
            Email address
          </label>
          <input
            id="email"
            type="email"
            name="email"
            autoComplete="email"
            placeholder="you@example.com"
            required
            value={email}
            aria-invalid={error ? true : undefined}
            onChange={(event) => setEmail(event.target.value)}
            className={inputClass}
          />
        </div>

        <div className="flex flex-col gap-2">
          <label htmlFor="password" className="text-foreground text-sm font-medium">
            Password
          </label>
          <div className="relative">
            <input
              id="password"
              type={showPassword ? 'text' : 'password'}
              name="password"
              autoComplete="current-password"
              placeholder="Your password"
              required
              value={password}
              aria-invalid={error ? true : undefined}
              onChange={(event) => setPassword(event.target.value)}
              className={cn(inputClass, 'pr-11')}
            />
            <button
              type="button"
              onClick={() => setShowPassword((shown) => !shown)}
              className="text-muted-foreground hover:text-foreground focus-visible:ring-primary/30 absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-lg outline-none focus-visible:ring-2"
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              aria-pressed={showPassword}
            >
              {showPassword ? <EyeSlashIcon size={18} /> : <EyeIcon size={18} />}
            </button>
          </div>
        </div>

        {error && (
          <p
            role="alert"
            className="border-destructive/25 bg-destructive/8 text-destructive flex items-start gap-2 rounded-lg border px-3 py-2.5 text-sm"
          >
            <WarningCircleIcon size={18} weight="fill" className="mt-px shrink-0" />
            {error}
          </p>
        )}

        <Button
          type="submit"
          disabled={busy}
          className="h-11 rounded-lg text-[15px] font-semibold shadow-sm"
        >
          {busy ? (
            <>
              <CircleNotchIcon className="animate-spin" weight="bold" />
              {waking ? 'Starting up, this can take a minute…' : 'Signing in…'}
            </>
          ) : (
            <>
              Sign in
              <ArrowRightIcon weight="bold" />
            </>
          )}
        </Button>
      </form>

      <section aria-labelledby="demo-accounts" className="flex flex-col gap-3">
        <div className="flex items-center gap-3">
          <span className="bg-border h-px flex-1" />
          <h2
            id="demo-accounts"
            className="text-muted-foreground text-xs font-medium tracking-wide uppercase"
          >
            Demo accounts
          </h2>
          <span className="bg-border h-px flex-1" />
        </div>
        <ul className="bg-card divide-border overflow-hidden rounded-xl border shadow-xs">
          {DEMO_ACCOUNTS.map((account) => {
            const selected = email === account.email;
            return (
              <li key={account.email} className="border-border not-last:border-b">
                <button
                  type="button"
                  onClick={() => fillDemoAccount(account.email)}
                  aria-pressed={selected}
                  className={cn(
                    'hover:bg-muted/70 focus-visible:bg-muted/70 flex w-full items-center gap-3 px-3.5 py-2.5 text-left outline-none',
                    selected && 'bg-accent hover:bg-accent'
                  )}
                >
                  <span className="bg-primary/10 text-primary flex size-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold">
                    {initials(account.name)}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="text-foreground block truncate text-sm font-medium">
                      {account.name}
                    </span>
                    <span className="text-muted-foreground block truncate text-xs">
                      {account.about}
                    </span>
                  </span>
                  <span
                    className={cn(
                      'text-xs font-medium',
                      selected ? 'text-primary' : 'text-muted-foreground'
                    )}
                  >
                    {selected ? 'Selected' : 'Use'}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        <p className="text-muted-foreground text-center text-xs">
          Every demo account uses the password{' '}
          <code className="text-foreground font-mono">{DEMO_PASSWORD}</code>
        </p>
      </section>
    </div>
  );
}
