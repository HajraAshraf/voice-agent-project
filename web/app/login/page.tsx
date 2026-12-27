import { redirect } from 'next/navigation';
import { BackendDown } from '@/components/app/backend-down';
import { BrandLogo } from '@/components/app/brand-logo';
import { LoginForm } from '@/components/app/login-form';
import { LoginShowcase } from '@/components/app/login-showcase';
import { ThemeToggle } from '@/components/app/theme-toggle';
import { BRAND } from '@/lib/brand';
import { getLogin } from '@/lib/login';

export const metadata = { title: `Sign in · ${BRAND.supportName}` };

export default async function LoginPage() {
  const login = await getLogin();
  if (login.status === 'logged-in') redirect('/');

  return (
    <div className="grid min-h-svh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <LoginShowcase />

      <div className="flex min-h-svh flex-col">
        <header className="flex items-center justify-between px-6 py-5 sm:px-10">
          <BrandLogo label="Support" className="lg:invisible" />
          <ThemeToggle />
        </header>

        <main className="flex flex-1 items-center justify-center px-6 pb-10 sm:px-10">
          <div className="flex w-full max-w-[400px] flex-col gap-6">
            {login.status === 'backend-down' && <BackendDown />}
            <LoginForm />
          </div>
        </main>

        <footer className="text-muted-foreground flex flex-col gap-1 px-6 py-5 text-xs sm:flex-row sm:justify-between sm:px-10">
          <span>
            © {new Date().getFullYear()} {BRAND.fullName}
          </span>
          <span>Calls are answered by an AI assistant and may be recorded.</span>
        </footer>
      </div>
    </div>
  );
}
