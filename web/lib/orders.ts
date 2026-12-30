import { cookies } from 'next/headers';
import { BACKEND_URL } from '@/lib/backend';

export type OrderStatus =
  | 'placed'
  | 'shipped'
  | 'out_for_delivery'
  | 'delivered'
  | 'return_requested'
  | 'cancelled';

export type PaymentMethod = 'card' | 'upi' | 'cod' | 'wallet';
export type RefundStatus = 'scheduled' | 'awaiting_review' | 'approved' | 'rejected';

export interface Refund {
  amount_paise: number;
  method: PaymentMethod;
  status: RefundStatus;
}

export interface Order {
  id: string;
  order_number: string;
  status: OrderStatus;
  total_paise: number;
  currency: string;
  placed_at: string;
  shipped_at: string | null;
  delivered_at: string | null;
  cancelled_at: string | null;
  expected_delivery: string | null;
  courier: string | null;
  tracking_number: string | null;
  payment_method: PaymentMethod;
  items: {
    product_name: string;
    quantity: number;
    unit_price_paise: number;
    category: 'electronics' | 'large_appliance' | 'general' | 'non_returnable';
  }[];
  /** Oldest first. A cancelled or returned order has one. */
  refunds: Refund[];
}

/** The logged-in customer's orders, newest first, or null if they couldn't be loaded.
 * Runs on the server, so the page arrives with them already filled in. */
export async function getOrders(): Promise<Order[] | null> {
  const session = (await cookies()).get('session');
  if (!session) return null;
  try {
    const response = await fetch(`${BACKEND_URL}/orders`, {
      headers: { cookie: `session=${session.value}` },
      cache: 'no-store',
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}
