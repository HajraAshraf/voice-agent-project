import { ClockIcon, PackageIcon, ShieldCheckIcon } from '@phosphor-icons/react/dist/ssr';
import { BrandLogo } from '@/components/app/brand-logo';

const FEATURES = [
  {
    icon: PackageIcon,
    title: 'Order status in seconds',
    body: 'Ask where an order is and hear the status, courier and delivery date straight away.',
  },
  {
    icon: ClockIcon,
    title: 'No queue, day or night',
    body: 'The assistant picks up the moment you call, at any hour.',
  },
  {
    icon: ShieldCheckIcon,
    title: 'Only your account',
    body: 'The assistant can see your own orders and nothing else, and every lookup is logged.',
  },
];

/** The brand panel beside the sign-in form, on wide screens only. */
export function LoginShowcase() {
  return (
    <aside className="relative hidden overflow-hidden bg-[oklch(0.27_0.09_268)] text-white lg:flex lg:flex-col">
      {/* Soft light from the top corner and a faint grid, so the panel isn't flat. */}
      <div className="pointer-events-none absolute -top-40 -left-32 size-[560px] rounded-full bg-[oklch(0.55_0.2_268)] opacity-40 blur-[120px]" />
      <div className="pointer-events-none absolute right-[-120px] bottom-[-160px] size-[420px] rounded-full bg-[oklch(0.6_0.16_200)] opacity-25 blur-[120px]" />
      <div
        className="pointer-events-none absolute inset-0 opacity-[0.07]"
        style={{
          backgroundImage:
            'linear-gradient(white 1px, transparent 1px), linear-gradient(90deg, white 1px, transparent 1px)',
          backgroundSize: '44px 44px',
          maskImage: 'radial-gradient(ellipse at 30% 20%, black 20%, transparent 70%)',
        }}
      />

      <div className="relative flex flex-1 flex-col px-12 py-10 xl:px-16">
        <BrandLogo label="Support" inverted />

        <div className="flex flex-1 flex-col justify-center gap-10 py-12">
          <div className="max-w-md">
            <p className="text-sm font-medium tracking-wide text-white/60 uppercase">
              Voice support
            </p>
            <h2 className="mt-3 text-4xl leading-[1.15] font-semibold tracking-tight text-balance xl:text-[42px]">
              Ask about your order. Get an answer, out loud.
            </h2>
          </div>

          <CallPreview />

          <ul className="grid max-w-md gap-5">
            {FEATURES.map(({ icon: Icon, title, body }) => (
              <li key={title} className="flex gap-4">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-white/10 ring-1 ring-white/15">
                  <Icon size={18} weight="bold" />
                </span>
                <span>
                  <span className="block text-sm font-semibold">{title}</span>
                  <span className="block pt-0.5 text-sm leading-relaxed text-white/65">{body}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </aside>
  );
}

/** A still of a call in progress, to show what the product does. */
function CallPreview() {
  return (
    <div className="max-w-md rounded-2xl bg-white/[0.07] p-4 shadow-2xl ring-1 ring-white/15 backdrop-blur">
      <div className="flex items-center justify-between pb-3">
        <div className="flex items-center gap-2.5">
          <span className="relative flex size-2.5">
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-emerald-400 opacity-60" />
            <span className="relative inline-flex size-2.5 rounded-full bg-emerald-400" />
          </span>
          <span className="text-sm font-medium">Support call</span>
        </div>
        <div className="flex h-4 items-end gap-[3px]" aria-hidden="true">
          {[40, 75, 100, 60, 85, 45, 70].map((height, i) => (
            <span
              key={i}
              className="w-[3px] rounded-full bg-white/70"
              style={{ height: `${height}%` }}
            />
          ))}
        </div>
      </div>
      <div className="flex flex-col gap-2 text-sm">
        <p className="self-end rounded-2xl rounded-br-md bg-white px-3.5 py-2 text-[oklch(0.25_0.05_268)]">
          Where&apos;s the laptop I ordered last week?
        </p>
        <p className="flex items-center gap-2 self-start rounded-full bg-white/10 px-3 py-1 text-xs text-white/75">
          <PackageIcon size={12} weight="bold" />
          Order 451792: shipped and on its way
        </p>
        <p className="self-start rounded-2xl rounded-bl-md bg-white/12 px-3.5 py-2 text-white/90">
          It shipped with Blue Dart two days ago and should reach you on Thursday.
        </p>
      </div>
    </div>
  );
}
