import { AdminDocuments } from '@/components/app/admin-documents';
import { BrandLogo } from '@/components/app/brand-logo';
import { ThemeToggle } from '@/components/app/theme-toggle';
import { BRAND } from '@/lib/brand';

export const metadata = {
  title: `Admin · ${BRAND.supportName}`,
  robots: { index: false },
};

/** Where staff review large refunds and manage the PDFs the assistant answers from. Not linked from the customer site;
 * every request needs the admin key, which the backend checks. */
export default function AdminPage() {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="bg-card/80 sticky top-0 z-40 border-b backdrop-blur">
        <div className="mx-auto flex h-16 w-full max-w-4xl items-center justify-between gap-4 px-4 sm:px-6">
          <BrandLogo label="Admin" />
          <ThemeToggle />
        </div>
      </header>
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-8 sm:px-6 sm:py-12">
        <AdminDocuments />
      </main>
    </div>
  );
}
