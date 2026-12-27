import { cookies } from 'next/headers';
import { BACKEND_URL } from '@/lib/backend';

export interface Customer {
  id: string;
  name: string;
  email: string;
}

export type LoginState =
  | { status: 'logged-in'; customer: Customer }
  | { status: 'logged-out' }
  | { status: 'backend-down' };

/** Asks the backend who is logged in. Runs on the server, before the page is sent. */
export async function getLogin(): Promise<LoginState> {
  const session = (await cookies()).get('session');
  if (!session) return { status: 'logged-out' };

  try {
    const response = await fetch(`${BACKEND_URL}/auth/me`, {
      // Pass on only the login cookie, not any other cookie the browser has for localhost.
      headers: { cookie: `session=${session.value}` },
      cache: 'no-store',
    });
    if (response.status === 401) return { status: 'logged-out' };
    if (!response.ok) return { status: 'backend-down' };
    return { status: 'logged-in', customer: await response.json() };
  } catch {
    return { status: 'backend-down' };
  }
}
