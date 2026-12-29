import {
  ArrowRightIcon,
  ChatTextIcon,
  ClockIcon,
  LockIcon,
  MicrophoneIcon,
  PhoneCallIcon,
} from '@phosphor-icons/react/dist/ssr';
import { OrderList } from '@/components/app/order-list';
import { RecentConversations } from '@/components/app/recent-conversations';
import { Button } from '@/components/ui/button';
import { BRAND } from '@/lib/brand';
import type { Conversation } from '@/lib/conversations';
import type { Order } from '@/lib/orders';

/** Things to try saying, taken from the customer's own orders where possible. */
function suggestions(orders: Order[]): string[] {
  const open = orders.find((o) => !['delivered', 'cancelled'].includes(o.status));
  const delivered = orders.find((o) => o.status === 'delivered');
  const ideas = [
    open && `Where is my order ${open.order_number}?`,
    delivered ? `Can I still return my ${shortName(delivered)}?` : 'How long do refunds take?',
    open && open.courier && `Which courier is bringing my ${shortName(open)}?`,
    delivered && `When was my ${shortName(delivered)} delivered?`,
    'What orders do I have with you?',
  ];
  return ideas.filter((idea): idea is string => Boolean(idea)).slice(0, 3);
}

function shortName(order: Order): string {
  const name = order.items[0]?.product_name ?? 'order';
  // "Sony WH-1000XM5 headphones" → "headphones": the last word is what people say.
  return name.split(' ').at(-1)!.toLowerCase();
}

interface HomeViewProps {
  firstName: string;
  orders: Order[] | null;
  conversations: Conversation[] | null;
  /** True right after a call, while the assistant is still writing its note. */
  afterCall: boolean;
  onStartCall: () => void;
}

export function HomeView({
  firstName,
  orders,
  conversations,
  afterCall,
  onStartCall,
}: HomeViewProps) {
  return (
    <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 sm:py-12">
      <div className="pb-8">
        <h1 className="text-foreground text-2xl font-semibold tracking-tight sm:text-[28px]">
          Welcome back, {firstName}
        </h1>
        <p className="text-muted-foreground pt-1.5">How can we help you today?</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-6">
          <section className="bg-card relative overflow-hidden rounded-2xl border shadow-xs">
            <div className="from-primary/10 pointer-events-none absolute inset-x-0 top-0 h-40 bg-linear-to-b to-transparent" />
            <div className="relative flex flex-col gap-6 p-6 sm:p-8">
              <div className="flex items-start justify-between gap-4">
                <span className="bg-primary text-primary-foreground flex size-12 items-center justify-center rounded-xl shadow-sm">
                  <PhoneCallIcon size={24} weight="fill" />
                </span>
                <span className="bg-success/12 dark:text-success inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium text-[oklch(0.45_0.12_155)]">
                  <span className="bg-success size-1.5 rounded-full" />
                  Available now
                </span>
              </div>

              <div>
                <h2 className="text-foreground text-xl font-semibold tracking-tight">
                  Talk to {BRAND.supportName}
                </h2>
                <p className="text-muted-foreground max-w-lg pt-1.5 leading-relaxed">
                  Our AI support assistant can check any of your orders, tell you when it will
                  arrive, and answer questions about returns, refunds, delivery, warranty and
                  payments, straight from our policies.
                </p>
              </div>

              <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                <Button
                  size="lg"
                  onClick={onStartCall}
                  className="h-12 rounded-xl px-6 text-[15px] font-semibold shadow-sm"
                >
                  <MicrophoneIcon weight="fill" className="size-5" />
                  Start voice call
                  <ArrowRightIcon weight="bold" />
                </Button>
                <p className="text-muted-foreground text-xs leading-relaxed sm:max-w-56">
                  Your browser will ask to use your microphone. You can also type during the call.
                </p>
              </div>

              <dl className="text-muted-foreground grid gap-3 border-t pt-5 text-xs sm:grid-cols-3">
                <div className="flex items-center gap-2">
                  <ClockIcon size={16} className="text-foreground/70" />
                  <dt className="sr-only">Wait</dt>
                  <dd>No waiting, 24/7</dd>
                </div>
                <div className="flex items-center gap-2">
                  <LockIcon size={16} className="text-foreground/70" />
                  <dt className="sr-only">Privacy</dt>
                  <dd>Sees only your account</dd>
                </div>
                <div className="flex items-center gap-2">
                  <ChatTextIcon size={16} className="text-foreground/70" />
                  <dt className="sr-only">Transcript</dt>
                  <dd>Live transcript on screen</dd>
                </div>
              </dl>
            </div>
          </section>

          <section className="bg-card rounded-2xl border p-6 shadow-xs">
            <h2 className="text-foreground text-sm font-semibold">Try asking</h2>
            <ul className="flex flex-wrap gap-2 pt-3">
              {suggestions(orders ?? []).map((idea) => (
                <li
                  key={idea}
                  className="bg-muted/70 text-foreground/85 rounded-full border px-3.5 py-1.5 text-sm"
                >
                  “{idea}”
                </li>
              ))}
            </ul>
            <p className="text-muted-foreground pt-4 text-xs leading-relaxed">
              The assistant can explain our returns and cancellation policies, but can&apos;t start
              a return or cancel an order yet.
            </p>
          </section>
        </div>

        <div className="flex flex-col gap-6">
          <section className="bg-card h-fit overflow-hidden rounded-2xl border shadow-xs">
            <div className="flex items-center justify-between border-b px-5 py-4">
              <h2 className="text-foreground text-sm font-semibold">Your recent orders</h2>
              {orders && (
                <span className="text-muted-foreground text-xs">
                  {orders.length} {orders.length === 1 ? 'order' : 'orders'}
                </span>
              )}
            </div>
            {orders ? (
              <OrderList orders={orders} />
            ) : (
              <p className="text-muted-foreground px-5 py-10 text-center text-sm">
                We couldn&apos;t load your orders just now. The assistant can still look them up on
                a call.
              </p>
            )}
          </section>
          <RecentConversations initial={conversations} afterCall={afterCall} />
        </div>
      </div>
    </main>
  );
}
