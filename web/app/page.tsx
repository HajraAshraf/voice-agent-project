import { redirect } from 'next/navigation';
import { BackendDown } from '@/components/app/backend-down';
import { CallScreen } from '@/components/app/call-screen';
import { getLogin } from '@/lib/login';
import { getOrders } from '@/lib/orders';

export default async function Page() {
  const login = await getLogin();
  if (login.status === 'logged-out') redirect('/login');
  if (login.status === 'backend-down') {
    return (
      <main className="flex min-h-svh items-center justify-center p-6">
        <div className="w-full max-w-md">
          <BackendDown />
        </div>
      </main>
    );
  }

  return <CallScreen customer={login.customer} orders={await getOrders()} />;
}
