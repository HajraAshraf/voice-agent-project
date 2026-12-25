'use client';

import { useCallback, useState } from 'react';
import { useRouter } from 'next/navigation';
import { WarningIcon } from '@phosphor-icons/react/dist/ssr';
import { Call } from '@/components/app/call';
import { WelcomeView } from '@/components/app/welcome-view';
import { Button } from '@/components/ui/button';
import { Toaster } from '@/components/ui/sonner';
import type { Customer } from '@/lib/login';

interface CallScreenProps {
  customer: Customer;
}

export function CallScreen({ customer }: CallScreenProps) {
  const router = useRouter();
  const [inCall, setInCall] = useState(false);
  const endCall = useCallback(() => setInCall(false), []);

  const logOut = useCallback(async () => {
    await fetch('/api/auth/logout', { method: 'POST' });
    router.replace('/login');
    router.refresh();
  }, [router]);

  return (
    <>
      {inCall ? (
        // Mounted fresh for every call, so each Start gets a new call pass and a new room.
        <Call onEnd={endCall} onLoggedOut={logOut} />
      ) : (
        <>
          <header className="fixed inset-x-0 top-0 flex items-center justify-end gap-3 p-4 text-sm">
            <span className="text-muted-foreground">{customer.email}</span>
            <Button variant="outline" size="sm" onClick={logOut}>
              Log out
            </Button>
          </header>
          <main className="grid h-svh grid-cols-1 place-content-center">
            <WelcomeView name={customer.name} onStartCall={() => setInCall(true)} />
          </main>
        </>
      )}
      <Toaster
        icons={{
          warning: <WarningIcon weight="bold" />,
        }}
        position="top-center"
        className="toaster group"
        style={
          {
            '--normal-bg': 'var(--popover)',
            '--normal-text': 'var(--popover-foreground)',
            '--normal-border': 'var(--border)',
          } as React.CSSProperties
        }
      />
    </>
  );
}
