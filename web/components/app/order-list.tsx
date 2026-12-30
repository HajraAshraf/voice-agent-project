import { PackageIcon } from '@phosphor-icons/react/dist/ssr';
import { formatDay, formatMoney } from '@/lib/format';
import type { Order, OrderStatus, PaymentMethod, Refund } from '@/lib/orders';
import { cn } from '@/lib/shadcn/utils';

const STATUS: Record<OrderStatus, { label: string; className: string }> = {
  placed: {
    label: 'Processing',
    className: 'bg-warning/15 text-[oklch(0.5_0.12_65)] dark:text-warning',
  },
  shipped: { label: 'Shipped', className: 'bg-primary/12 text-primary' },
  out_for_delivery: { label: 'Out for delivery', className: 'bg-primary/12 text-primary' },
  delivered: {
    label: 'Delivered',
    className: 'bg-success/15 text-[oklch(0.45_0.12_155)] dark:text-success',
  },
  return_requested: {
    label: 'Return requested',
    className: 'bg-warning/15 text-[oklch(0.5_0.12_65)] dark:text-warning',
  },
  cancelled: { label: 'Cancelled', className: 'bg-muted text-muted-foreground' },
};

const REFUND_TO: Record<PaymentMethod, string> = {
  card: 'your card',
  upi: 'your UPI account',
  cod: 'Meridian Wallet',
  wallet: 'Meridian Wallet',
};

function refundLine({ amount_paise, method, status }: Refund): string {
  const amount = formatMoney(amount_paise);
  switch (status) {
    case 'awaiting_review':
      return `Refund of ${amount} pending review`;
    case 'rejected':
      return `Refund of ${amount} declined after review`;
    default:
      return `Refund of ${amount} on its way to ${REFUND_TO[method]}`;
  }
}

function progressLine(order: Order): string {
  switch (order.status) {
    case 'delivered':
      return order.delivered_at ? `Delivered ${formatDay(order.delivered_at)}` : 'Delivered';
    case 'cancelled':
      return order.cancelled_at ? `Cancelled ${formatDay(order.cancelled_at)}` : 'Cancelled';
    case 'return_requested':
      return 'A courier will collect it in 2–3 days';
    default: {
      const arriving = order.expected_delivery
        ? `Arriving by ${formatDay(order.expected_delivery)}`
        : 'Preparing your order';
      return order.courier ? `${arriving} · ${order.courier}` : arriving;
    }
  }
}

export function StatusBadge({ status }: { status: OrderStatus }) {
  const { label, className } = STATUS[status];
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium',
        className
      )}
    >
      {label}
    </span>
  );
}

export function OrderList({ orders }: { orders: Order[] }) {
  if (orders.length === 0) {
    return (
      <div className="text-muted-foreground flex flex-col items-center gap-2 px-6 py-10 text-center text-sm">
        <PackageIcon size={28} />
        You haven&apos;t placed any orders yet.
      </div>
    );
  }

  return (
    <ul className="divide-y">
      {orders.map((order) => {
        const [first, ...rest] = order.items;
        const title = first
          ? `${first.product_name}${rest.length ? ` + ${rest.length} more` : ''}`
          : `Order ${order.order_number}`;
        return (
          <li key={order.id} className="flex gap-3.5 px-5 py-4">
            <span className="bg-muted text-muted-foreground flex size-11 shrink-0 items-center justify-center rounded-lg">
              <PackageIcon size={20} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-start justify-between gap-3">
                <p className="text-foreground truncate text-sm font-medium">
                  {first && first.quantity > 1 ? `${first.quantity} × ` : ''}
                  {title}
                </p>
                <StatusBadge status={order.status} />
              </div>
              <p className="text-muted-foreground pt-0.5 text-xs">
                Order{' '}
                <span className="text-foreground/80 font-mono tracking-wide">
                  {order.order_number}
                </span>{' '}
                · {formatMoney(order.total_paise)}
              </p>
              <p className="text-muted-foreground pt-1.5 text-xs">{progressLine(order)}</p>
              {order.refunds.map((refund, index) => (
                <p
                  key={index}
                  className={cn(
                    'pt-1 text-xs font-medium',
                    refund.status === 'awaiting_review'
                      ? 'dark:text-warning text-[oklch(0.5_0.12_65)]'
                      : refund.status === 'rejected'
                        ? 'text-muted-foreground'
                        : 'dark:text-success text-[oklch(0.45_0.12_155)]'
                  )}
                >
                  {refundLine(refund)}
                </p>
              ))}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
