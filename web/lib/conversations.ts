import { cookies } from 'next/headers';
import { BACKEND_URL } from '@/lib/backend';

/** A call the assistant remembers: the short note it wrote when the call ended. */
export interface Conversation {
  call_id: string;
  started_at: string;
  summary: string;
}

/** The logged-in customer's remembered calls, newest first, or null if they couldn't be
 * loaded. Runs on the server, like getOrders. */
export async function getConversations(): Promise<Conversation[] | null> {
  const session = (await cookies()).get('session');
  if (!session) return null;
  try {
    const response = await fetch(`${BACKEND_URL}/calls/recent`, {
      headers: { cookie: `session=${session.value}` },
      cache: 'no-store',
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}
