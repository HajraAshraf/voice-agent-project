import { BRAND } from '@/lib/brand';
import { cn } from '@/lib/shadcn/utils';

/** A shopping bag with a sound wave across it: a store you can talk to. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={cn('size-8 shrink-0', className)}
    >
      <rect width="32" height="32" rx="9" className="fill-primary" />
      <path
        d="M11.5 12V11a4.5 4.5 0 0 1 9 0v1"
        className="stroke-primary-foreground"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <path
        d="M9 13.5h14l-1.1 10.2a2 2 0 0 1-2 1.8h-7.8a2 2 0 0 1-2-1.8L9 13.5Z"
        className="fill-primary-foreground/20 stroke-primary-foreground"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path
        d="M13 18.5v2M16 17v5M19 18.5v2"
        className="stroke-primary-foreground"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  );
}

interface BrandLogoProps {
  className?: string;
  /** Shown after the store name, such as "Support". */
  label?: string;
  inverted?: boolean;
}

export function BrandLogo({ className, label, inverted = false }: BrandLogoProps) {
  return (
    <span className={cn('flex items-center gap-2.5', className)}>
      <BrandMark />
      <span className="flex items-baseline gap-1.5 text-[17px] leading-none tracking-tight">
        <span className={cn('font-semibold', inverted ? 'text-white' : 'text-foreground')}>
          {BRAND.name}
        </span>
        {label && (
          <span className={cn('font-normal', inverted ? 'text-white/70' : 'text-muted-foreground')}>
            {label}
          </span>
        )}
      </span>
    </span>
  );
}
