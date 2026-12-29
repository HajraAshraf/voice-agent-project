'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { toast } from 'sonner';
import { ArrowCounterClockwiseIcon, CircleNotchIcon } from '@phosphor-icons/react';

/** Everyone shares the demo accounts, so whoever cancels an order would otherwise change it for
 * the next visitor too. This puts this customer's orders back as they started. */
export function ResetOrders() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function reset() {
    setBusy(true);
    try {
      const response = await fetch('/api/orders/reset', { method: 'POST' });
      if (!response.ok) throw new Error(String(response.status));
      router.refresh();
      toast('Demo orders reset', { description: 'Your orders are back as they started.' });
    } catch {
      toast.warning('We couldn’t reset your orders just now. Please try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      onClick={reset}
      disabled={busy}
      className="text-muted-foreground hover:text-foreground inline-flex items-center gap-1 text-xs font-medium transition-colors disabled:opacity-60"
    >
      {busy ? (
        <CircleNotchIcon size={12} className="animate-spin" />
      ) : (
        <ArrowCounterClockwiseIcon size={12} weight="bold" />
      )}
      Reset demo orders
    </button>
  );
}
