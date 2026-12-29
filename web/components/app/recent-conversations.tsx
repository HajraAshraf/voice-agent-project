'use client';

import { useEffect, useState } from 'react';
import { ChatsCircleIcon, CircleNotchIcon } from '@phosphor-icons/react';
import { Button } from '@/components/ui/button';
import type { Conversation } from '@/lib/conversations';
import { formatClock, formatDay } from '@/lib/format';

// The assistant writes its note a few seconds after a call ends, so look again a little later.
const AFTER_CALL_CHECKS_MS = [4_000, 10_000];

async function fetchConversations(): Promise<Conversation[] | null> {
  try {
    const response = await fetch('/api/calls/recent', { cache: 'no-store' });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

interface RecentConversationsProps {
  initial: Conversation[] | null;
  afterCall: boolean;
}

export function RecentConversations({ initial, afterCall }: RecentConversationsProps) {
  const [conversations, setConversations] = useState(initial);
  const [forgetting, setForgetting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!afterCall) return;
    const timers = AFTER_CALL_CHECKS_MS.map((delay) =>
      setTimeout(async () => {
        const latest = await fetchConversations();
        if (latest) setConversations(latest);
      }, delay)
    );
    return () => timers.forEach(clearTimeout);
  }, [afterCall]);

  async function forget() {
    setForgetting(true);
    setError(null);
    try {
      const response = await fetch('/api/calls/summaries', { method: 'DELETE' });
      if (!response.ok) throw new Error(String(response.status));
      setConversations([]);
    } catch {
      setError('We couldn’t clear them just now. Please try again.');
    } finally {
      setForgetting(false);
    }
  }

  return (
    <section className="bg-card h-fit overflow-hidden rounded-2xl border shadow-xs">
      <div className="border-b px-5 py-4">
        <h2 className="text-foreground text-sm font-semibold">Your recent conversations</h2>
        <p className="text-muted-foreground pt-0.5 text-xs">
          The assistant reads these notes at the start of your next call.
        </p>
      </div>
      {conversations === null ? (
        <p className="text-muted-foreground px-5 py-8 text-center text-sm">
          We couldn&apos;t load your conversations just now.
        </p>
      ) : conversations.length === 0 ? (
        <div className="text-muted-foreground flex flex-col items-center gap-2 px-6 py-8 text-center text-sm">
          <ChatsCircleIcon size={28} />
          After a call, a short note appears here, so the assistant can pick up where you left off.
        </div>
      ) : (
        <>
          <ul className="divide-y">
            {conversations.map((conversation) => (
              <li key={conversation.call_id} className="px-5 py-3.5">
                <p className="text-muted-foreground text-xs">
                  {formatDay(conversation.started_at)}, {formatClock(conversation.started_at)}
                </p>
                <p className="text-foreground/90 pt-1 text-sm leading-relaxed">
                  {conversation.summary}
                </p>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t px-5 py-3">
            <p className="text-destructive text-xs" role="alert">
              {error}
            </p>
            <Button variant="ghost" size="sm" onClick={forget} disabled={forgetting}>
              {forgetting && <CircleNotchIcon className="animate-spin" />}
              Forget my past calls
            </Button>
          </div>
        </>
      )}
    </section>
  );
}
