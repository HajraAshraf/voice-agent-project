'use client';

import { SignOutIcon } from '@phosphor-icons/react';
import { BrandLogo } from '@/components/app/brand-logo';
import { ThemeToggle } from '@/components/app/theme-toggle';
import { Button } from '@/components/ui/button';
import { initials } from '@/lib/format';
import type { Customer } from '@/lib/login';

interface AppHeaderProps {
  customer: Customer;
  onLogOut: () => void;
}

export function AppHeader({ customer, onLogOut }: AppHeaderProps) {
  return (
    <header className="bg-card/80 sticky top-0 z-40 border-b backdrop-blur">
      <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <BrandLogo label="Support" />
        <div className="flex items-center gap-2 sm:gap-4">
          <ThemeToggle className="hidden sm:flex" />
          <span className="bg-border hidden h-6 w-px sm:block" />
          <div className="flex items-center gap-3">
            <span className="bg-primary/10 text-primary flex size-9 items-center justify-center rounded-full text-sm font-semibold">
              {initials(customer.name)}
            </span>
            <span className="hidden flex-col leading-tight md:flex">
              <span className="text-foreground text-sm font-medium">{customer.name}</span>
              <span className="text-muted-foreground text-xs">{customer.email}</span>
            </span>
          </div>
          <Button variant="ghost" size="sm" onClick={onLogOut} className="text-muted-foreground">
            <SignOutIcon weight="bold" />
            <span className="hidden sm:inline">Sign out</span>
          </Button>
        </div>
      </div>
    </header>
  );
}
