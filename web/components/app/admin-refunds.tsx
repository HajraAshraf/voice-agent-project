'use client';

import { useCallback, useEffect, useState } from 'react';
import { CheckIcon, CircleNotchIcon, SealCheckIcon, XIcon } from '@phosphor-icons/react';
import { Button } from '@/components/ui/button';
import { formatDay, formatMoney } from '@/lib/format';
import type { PaymentMethod } from '@/lib/orders';

/** One refund the assistant booked that is too large to pay without a person looking first
 * (backend/app/admin.py). */
interface ReviewRefund {
  id: string;
  order_number: string;
  customer_name: string;
  items: string[];
  kind: 'cancel' | 'return';
  reason: string | null;
  customer_reply: string | null;
  amount_paise: number;
  method: PaymentMethod;
  created_at: string;
}

const METHOD: Record<PaymentMethod, string> = {
  card: 'card',
  upi: 'UPI',
  cod: 'Meridian Wallet',
  wallet: 'Meridian Wallet',
};

/** "hurt my ears" → "Hurt my ears." */
function sentence(text: string): string {
  const trimmed = text.trim().replace(/[.!\s]+$/, '');
  return `${trimmed.charAt(0).toUpperCase()}${trimmed.slice(1)}.`;
}

export function AdminRefunds({ adminKey }: { adminKey: string }) {
  const [refunds, setRefunds] = useState<ReviewRefund[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const response = await fetch('/api/admin/refunds?refund_status=awaiting_review', {
        headers: { Authorization: `Bearer ${adminKey}` },
        cache: 'no-store',
      });
      if (!response.ok) throw new Error(String(response.status));
      setRefunds(await response.json());
    } catch {
      setError('We couldn’t load the refunds waiting for review.');
    }
  }, [adminKey]);

  useEffect(() => {
    load();
  }, [load]);

  async function review(refund: ReviewRefund, decision: 'approve' | 'reject') {
    setBusy(refund.id);
    setError(null);
    try {
      const response = await fetch(`/api/admin/refunds/${refund.id}/${decision}`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${adminKey}` },
      });
      // 409: someone else reviewed it first. Either way it has left the queue.
      if (!response.ok && response.status !== 409) throw new Error(String(response.status));
      setRefunds((current) => current?.filter((r) => r.id !== refund.id) ?? null);
    } catch {
      setError('That decision didn’t reach the backend. Please try again.');
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="flex flex-col gap-3">
      <div>
        <h2 className="text-foreground text-lg font-semibold tracking-tight">
          Refunds waiting for review
        </h2>
        <p className="text-muted-foreground pt-1 text-sm leading-relaxed">
          Refunds over the review limit wait here. The customer said yes on a call, and their exact
          words are shown.
        </p>
      </div>
      {error && (
        <p className="text-destructive text-sm" role="alert">
          {error}
        </p>
      )}
      <div className="bg-card overflow-hidden rounded-2xl border shadow-xs">
        {refunds === null ? (
          <p className="text-muted-foreground px-5 py-8 text-center text-sm">Loading…</p>
        ) : refunds.length === 0 ? (
          <p className="text-muted-foreground flex items-center justify-center gap-2 px-5 py-8 text-sm">
            <SealCheckIcon size={18} /> Nothing waiting.
          </p>
        ) : (
          <ul className="divide-y">
            {refunds.map((refund) => (
              <li
                key={refund.id}
                className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-foreground text-sm font-medium">
                    {formatMoney(refund.amount_paise)} to {METHOD[refund.method]} ·{' '}
                    {refund.kind === 'return' ? 'Return' : 'Cancellation'} of order{' '}
                    <span className="font-mono tracking-wide">{refund.order_number}</span>
                  </p>
                  <p className="text-muted-foreground truncate pt-0.5 text-xs">
                    {refund.customer_name} · {refund.items.join(', ')} ·{' '}
                    {formatDay(refund.created_at)}
                  </p>
                  {(refund.reason || refund.customer_reply) && (
                    <p className="text-muted-foreground pt-1 text-xs">
                      {refund.reason && <>Reason: {sentence(refund.reason)} </>}
                      {refund.customer_reply && (
                        <>Customer said “{refund.customer_reply.replace(/[.!\s]+$/, '')}”.</>
                      )}
                    </p>
                  )}
                </div>
                <div className="flex shrink-0 gap-2">
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={busy === refund.id}
                    onClick={() => review(refund, 'reject')}
                    className="text-muted-foreground hover:text-destructive"
                  >
                    <XIcon weight="bold" />
                    Reject
                  </Button>
                  <Button
                    size="sm"
                    disabled={busy === refund.id}
                    onClick={() => review(refund, 'approve')}
                  >
                    {busy === refund.id ? (
                      <CircleNotchIcon className="animate-spin" />
                    ) : (
                      <CheckIcon weight="bold" />
                    )}
                    Approve
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
