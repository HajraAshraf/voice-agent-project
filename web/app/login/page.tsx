import { redirect } from 'next/navigation';
import { BackendDown } from '@/components/app/backend-down';
import { LoginForm } from '@/components/app/login-form';
import { getLogin } from '@/lib/login';

export const metadata = { title: 'Log in · Voice support agent' };

export default async function LoginPage() {
  const login = await getLogin();
  if (login.status === 'logged-in') redirect('/');

  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-6 p-6">
      {login.status === 'backend-down' && <BackendDown />}
      <LoginForm />
    </main>
  );
}
