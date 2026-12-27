'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { TokenSource, type TokenSourceResponseObject } from 'livekit-client';
import { useSession } from '@livekit/components-react';
import { AgentSessionProvider } from '@/components/agents-ui/agent-session-provider';
import { StartAudioButton } from '@/components/agents-ui/start-audio-button';
import { CallView } from '@/components/app/call-view';
import { toastAlert, useAgentErrors } from '@/hooks/useAgentErrors';
import { useDebugMode } from '@/hooks/useDebug';

const IN_DEVELOPMENT = process.env.NODE_ENV !== 'production';

function CallSetup() {
  useDebugMode({ enabled: IN_DEVELOPMENT });
  useAgentErrors();

  return null;
}

/** The backend didn't give a call pass, so no call was started. */
class CallPassError extends Error {
  name = 'CallPassError';
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message);
  }
}

/** Turns a failed start into something the customer can act on. */
function describeStartError(error: unknown): { title: string; description: string } {
  if (error instanceof CallPassError && error.status === 429) {
    return { title: 'Demo call limit reached', description: error.message };
  }
  if (error instanceof CallPassError && error.status === 401) {
    return { title: 'Please log in again', description: 'Your login has expired.' };
  }
  const message = error instanceof Error ? `${error.name} ${error.message}` : String(error);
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

interface CallPass {
  connection: TokenSourceResponseObject;
  /** The agent hangs up after this many seconds. */
  maxCallSeconds: number;
}

/** Asks the backend for a new call: a pass for a new room, with the agent sent to it. */
async function requestCallPass(): Promise<CallPass> {
  const response = await fetch('/api/calls', { method: 'POST', credentials: 'same-origin' });
  if (!response.ok) {
    const body: { detail?: unknown } = await response.json().catch(() => ({}));
    const detail = typeof body.detail === 'string' ? body.detail : 'Please try again later.';
    throw new CallPassError(response.status, detail);
  }
  const body: { server_url: string; participant_token: string; max_call_seconds: number } =
    await response.json();
  return {
    connection: { serverUrl: body.server_url, participantToken: body.participant_token },
    maxCallSeconds: body.max_call_seconds,
  };
}

interface CallProps {
  /** Called once the call is over (`connected` true), or couldn't start. */
  onEnd: (connected: boolean) => void;
  onLoggedOut: () => void;
}

export function Call({ onEnd, onLoggedOut }: CallProps) {
  // LiveKit asks for the pass more than once (to warm up the connection, then to join).
  // Each ask must get the same pass, or every ask would open another call. The parent
  // mounts a new <Call> for every call, so the next call gets a new pass.
  const pass = useRef<Promise<TokenSourceResponseObject> | null>(null);
  const [maxCallSeconds, setMaxCallSeconds] = useState<number | null>(null);
  const tokenSource = useMemo(
    () =>
      TokenSource.custom(() => {
        pass.current ??= requestCallPass().then((callPass) => {
          setMaxCallSeconds(callPass.maxCallSeconds);
          return callPass.connection;
        });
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
      // Without a pass nothing connected, so there's nothing to end. Ending would make
      // LiveKit ask for the refused pass again, and that second failure goes uncaught.
      if (!(error instanceof CallPassError)) session.end();
      if (problem.title === 'Please log in again') onLoggedOut();
      else onEnd(false);
    });
  }, [session, onEnd, onLoggedOut]);

  useEffect(() => {
    if (session.isConnected) wasConnected.current = true;
    else if (wasConnected.current) onEnd(true);
  }, [session.isConnected, onEnd]);

  return (
    <AgentSessionProvider session={session}>
      <CallSetup />
      <CallView maxCallSeconds={maxCallSeconds} />
      <StartAudioButton label="Play the assistant's voice" />
    </AgentSessionProvider>
  );
}
