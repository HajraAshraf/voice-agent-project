'use client';

import { useCallback, useState } from 'react';
import { useRouter } from 'next/navigation';
import { toast } from 'sonner';
import { WarningIcon } from '@phosphor-icons/react/dist/ssr';
import { AppHeader } from '@/components/app/app-header';
import { Call } from '@/components/app/call';
import { HomeView } from '@/components/app/home-view';
import { Toaster } from '@/components/ui/sonner';
import type { Conversation } from '@/lib/conversations';
import type { Customer } from '@/lib/login';
import type { Order } from '@/lib/orders';

interface CallScreenProps {
  customer: Customer;
  orders: Order[] | null;
  conversations: Conversation[] | null;
}

export function CallScreen({ customer, orders, conversations }: CallScreenProps) {
  const router = useRouter();
  const [inCall, setInCall] = useState(false);
  const [afterCall, setAfterCall] = useState(false);
  const endCall = useCallback(
    (connected: boolean) => {
      setInCall(false);
      setAfterCall(connected);
      if (connected) {
        // The assistant may have cancelled an order or booked a return: fetch the list again.
        router.refresh();
        toast('Call ended', {
          description: 'Thanks for calling. You can start a new call any time.',
        });
      }
    },
    [router]
  );

  const logOut = useCallback(async () => {
    await fetch('/api/auth/logout', { method: 'POST' });
    router.replace('/login');
    router.refresh();
  }, [router]);

  return (
    <div className="flex min-h-svh flex-col">
      <AppHeader customer={customer} onLogOut={logOut} />
      {inCall ? (
        // Mounted fresh for every call, so each Start gets a new call pass and a new room.
        <Call onEnd={endCall} onLoggedOut={logOut} />
      ) : (
        <HomeView
          firstName={customer.name.split(' ')[0]}
          orders={orders}
          conversations={conversations}
          afterCall={afterCall}
          onStartCall={() => setInCall(true)}
        />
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
    </div>
  );
}
