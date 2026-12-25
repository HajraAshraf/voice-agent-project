'use client';

import { useEffect, useMemo, useRef } from 'react';
import { TokenSource, type TokenSourceResponseObject } from 'livekit-client';
import { useSession } from '@livekit/components-react';
import { AgentSessionProvider } from '@/components/agents-ui/agent-session-provider';
import { StartAudioButton } from '@/components/agents-ui/start-audio-button';
import { ViewController } from '@/components/app/view-controller';
import { toastAlert, useAgentErrors } from '@/hooks/useAgentErrors';
import { useDebugMode } from '@/hooks/useDebug';

const IN_DEVELOPMENT = process.env.NODE_ENV !== 'production';

function CallSetup() {
  useDebugMode({ enabled: IN_DEVELOPMENT });
  useAgentErrors();

  return null;
}

/** Turns a failed start into something the customer can act on. */
function describeStartError(error: unknown): { title: string; description: string } {
  const message = error instanceof Error ? `${error.name} ${error.message}` : String(error);
  if (message.includes('received 401')) {
    return { title: 'Please log in again', description: 'Your login has expired.' };
  }
  if (/NotAllowedError|Permission denied/i.test(message)) {
    return {
      title: 'Microphone blocked',
      description: 'Allow this site to use your microphone, then start the call again.',
    };
  }
  if (/NotFoundError|Requested device not found/i.test(message)) {
    return { title: 'No microphone found', description: 'Connect a microphone and try again.' };
  }
  return {
    title: "Couldn't start the call",
    description: 'Check that the backend is running, then try again.',
  };
}

/** Asks the backend for a new call: a pass for a new room, with the agent sent to it. */
async function requestCallPass(): Promise<TokenSourceResponseObject> {
  const response = await fetch('/api/calls', { method: 'POST', credentials: 'same-origin' });
  if (!response.ok) throw new Error(`Call request received ${response.status}`);
  const body: { server_url: string; participant_token: string } = await response.json();
  return { serverUrl: body.server_url, participantToken: body.participant_token };
}

interface CallProps {
  /** Called once the call is over, or couldn't start. */
  onEnd: () => void;
  onLoggedOut: () => void;
}

export function Call({ onEnd, onLoggedOut }: CallProps) {
  // LiveKit asks for the pass more than once (to warm up the connection, then to join).
  // Each ask must get the same pass, or every ask would open another call. The parent
  // mounts a new <Call> for every call, so the next call gets a new pass.
  const pass = useRef<Promise<TokenSourceResponseObject> | null>(null);
  const tokenSource = useMemo(
    () =>
      TokenSource.custom(() => {
        pass.current ??= requestCallPass();
        return pass.current;
      }),
    []
  );
  const session = useSession(tokenSource);

  // Refs, so React's development double-run of effects doesn't start two calls.
  const started = useRef(false);
  const wasConnected = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    // Joins the room with the microphone on. The agent was sent to the room by the pass.
    session.start().catch((error: unknown) => {
      console.warn('Call failed to start', error);
      const problem = describeStartError(error);
      toastAlert(problem);
      session.end();
      if (problem.title === 'Please log in again') onLoggedOut();
      else onEnd();
    });
  }, [session, onEnd, onLoggedOut]);

  useEffect(() => {
    if (session.isConnected) wasConnected.current = true;
    else if (wasConnected.current) onEnd();
  }, [session.isConnected, onEnd]);

  return (
    <AgentSessionProvider session={session}>
      <CallSetup />
      <main className="grid h-svh grid-cols-1 place-content-center">
        <ViewController />
      </main>
      <StartAudioButton label="Start Audio" />
    </AgentSessionProvider>
  );
}
