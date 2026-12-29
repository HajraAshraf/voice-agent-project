'use client';

import { useEffect, useMemo, useState } from 'react';
import {
  type AgentState,
  useAgent,
  useSessionContext,
  useSessionMessages,
  useTextStream,
  useVoiceAssistant,
} from '@livekit/components-react';
import {
  CheckCircleIcon,
  HourglassMediumIcon,
  LockIcon,
  MagnifyingGlassIcon,
  XCircleIcon,
} from '@phosphor-icons/react';
import { AgentAudioVisualizerBar } from '@/components/agents-ui/agent-audio-visualizer-bar';
import { AgentChatTranscript } from '@/components/agents-ui/agent-chat-transcript';
import { AgentControlBar } from '@/components/agents-ui/agent-control-bar';
import { BRAND } from '@/lib/brand';
import { formatClock, formatDuration } from '@/lib/format';
import { cn } from '@/lib/shadcn/utils';

/** The agent sends one message on this topic after each lookup (agent/src/agent.py). */
const ACTIVITY_TOPIC = 'support.activity';

/** Tools that only ask for a change: it waits for the customer's yes (backend/app/agent_tools.py). */
const WAITING_TOOLS = new Set(['request_cancellation', 'request_return']);

interface Activity {
  id: string;
  tool: string;
  summary: string;
  ok: boolean;
  at: string;
}

function parseActivity(text: string): Activity | null {
  try {
    const value = JSON.parse(text);
    return typeof value?.summary === 'string' ? (value as Activity) : null;
  } catch {
    return null;
  }
}

function describeState(state: AgentState | undefined, connected: boolean): string {
  if (!connected) return 'Connecting your call…';
  switch (state) {
    case 'listening':
      return 'Listening';
    case 'thinking':
      return 'Looking into it…';
    case 'speaking':
      return 'Speaking';
    case 'failed':
      return 'The assistant ran into a problem';
    default:
      return 'Joining the call…';
  }
}

/** Seconds since the call connected. */
function useCallTimer(connected: boolean) {
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (connected && startedAt === null) setStartedAt(Date.now());
  }, [connected, startedAt]);
  useEffect(() => {
    if (startedAt === null) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [startedAt]);
  return startedAt === null ? 0 : Math.max(0, Math.floor((now - startedAt) / 1000));
}

interface CallViewProps {
  /** The agent hangs up after this many seconds; null until the backend has said. */
  maxCallSeconds: number | null;
}

export function CallView({ maxCallSeconds }: CallViewProps) {
  const session = useSessionContext();
  const { messages } = useSessionMessages(session);
  const agent = useAgent();
  const { audioTrack } = useVoiceAssistant();
  const { textStreams } = useTextStream(ACTIVITY_TOPIC);
  const seconds = useCallTimer(session.isConnected);

  const activity = useMemo(
    () =>
      textStreams
        .map((stream) => parseActivity(stream.text))
        .filter((item): item is Activity => item !== null),
    [textStreams]
  );

  const connected = session.isConnected;
  const agentReady = connected && agent.isConnected;
  const visualizerState: AgentState = agentReady ? agent.state : 'connecting';
  const secondsLeft = maxCallSeconds === null ? null : Math.max(0, maxCallSeconds - seconds);

  return (
    <main className="mx-auto grid w-full max-w-6xl flex-1 gap-6 px-4 py-6 sm:px-6 lg:h-[calc(100svh-4rem)] lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)] lg:py-8">
      {/* The call itself */}
      <section className="bg-card flex flex-col overflow-hidden rounded-2xl border shadow-xs lg:min-h-0">
        <div className="flex items-center justify-between border-b px-5 py-3.5">
          <div className="flex items-center gap-2">
            <span className="relative flex size-2.5">
              {connected && (
                <span className="bg-success absolute inline-flex size-full animate-ping rounded-full opacity-60" />
              )}
              <span
                className={cn(
                  'relative inline-flex size-2.5 rounded-full',
                  connected ? 'bg-success' : 'bg-muted-foreground/50'
                )}
              />
            </span>
            <span className="text-foreground text-sm font-medium">
              {connected ? 'On call' : 'Connecting'}
            </span>
          </div>
          {secondsLeft === null ? (
            <span className="text-muted-foreground font-mono text-sm tabular-nums">
              {formatDuration(seconds)}
            </span>
          ) : (
            <span
              className={cn(
                'font-mono text-sm tabular-nums',
                secondsLeft <= 30 ? 'text-warning font-medium' : 'text-muted-foreground'
              )}
              title="Demo calls have a time limit"
            >
              {formatDuration(secondsLeft)} left
            </span>
          )}
        </div>

        <div className="flex flex-col items-center gap-5 px-6 pt-8 pb-6">
          <div className="from-primary/12 to-primary/4 ring-primary/10 flex size-44 items-center justify-center rounded-full bg-radial ring-1">
            <AgentAudioVisualizerBar
              size="lg"
              barCount={5}
              state={visualizerState}
              audioTrack={audioTrack}
              className="text-primary h-24 w-36 gap-2.5 *:min-h-5 *:w-5"
            />
          </div>
          <div className="text-center">
            <p className="text-foreground font-semibold">{BRAND.assistantName}</p>
            <p
              className={cn(
                'text-muted-foreground pt-0.5 text-sm',
                (!agentReady || agent.state === 'thinking') && 'shimmer shimmer-duration-2000'
              )}
              aria-live="polite"
            >
              {describeState(agent.state, agentReady)}
            </p>
          </div>
          <AgentControlBar
            variant="livekit"
            controls={{
              leave: true,
              microphone: true,
              chat: true,
              camera: false,
              screenShare: false,
            }}
            isConnected={connected}
            onDisconnect={session.end}
            className="w-full"
          />
          {maxCallSeconds !== null && (
            <p className="text-muted-foreground -mt-1 text-xs">
              Demo calls end after{' '}
              {maxCallSeconds % 60 === 0
                ? `${maxCallSeconds / 60} minute${maxCallSeconds === 60 ? '' : 's'}`
                : `${maxCallSeconds} seconds`}
              .
            </p>
          )}
        </div>

        <div className="flex min-h-0 flex-1 flex-col border-t">
          <div className="flex items-center justify-between px-5 pt-4 pb-2">
            <h2 className="text-foreground text-sm font-semibold">Account activity</h2>
            <span className="text-muted-foreground flex items-center gap-1 text-xs">
              <LockIcon size={12} weight="bold" />
              Logged
            </span>
          </div>
          {activity.length === 0 ? (
            <p className="text-muted-foreground px-5 pb-5 text-xs leading-relaxed">
              When the assistant looks something up on your account, you&apos;ll see it here.
            </p>
          ) : (
            <ul className="flex min-h-0 flex-col gap-1 overflow-y-auto px-3 pb-4">
              {activity.map((item) => (
                <li key={item.id} className="flex items-start gap-2.5 rounded-lg px-2 py-2">
                  {item.ok && WAITING_TOOLS.has(item.tool) ? (
                    <HourglassMediumIcon
                      size={18}
                      weight="fill"
                      className="text-warning mt-px shrink-0"
                      aria-label="Waiting for your answer"
                    />
                  ) : item.ok ? (
                    <CheckCircleIcon
                      size={18}
                      weight="fill"
                      className="text-success mt-px shrink-0"
                    />
                  ) : (
                    <XCircleIcon
                      size={18}
                      weight="fill"
                      className="text-destructive mt-px shrink-0"
                    />
                  )}
                  <span className="min-w-0 flex-1 text-sm">
                    <span className="text-foreground block">{item.summary}</span>
                    <span className="text-muted-foreground block text-xs">
                      {formatClock(item.at)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {/* What was said */}
      <section className="bg-card flex min-h-[420px] flex-col overflow-hidden rounded-2xl border shadow-xs lg:min-h-0">
        <div className="flex items-center justify-between border-b px-5 py-3.5">
          <h2 className="text-foreground text-sm font-semibold">Live transcript</h2>
          <span className="text-muted-foreground text-xs">
            {messages.length === 0
              ? 'Updates as you talk'
              : `${messages.length} ${messages.length === 1 ? 'message' : 'messages'}`}
          </span>
        </div>
        <div className="relative min-h-0 flex-1">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center gap-3 px-8 py-12 text-center">
              <span className="bg-muted text-muted-foreground flex size-12 items-center justify-center rounded-full">
                <MagnifyingGlassIcon size={22} />
              </span>
              <p className="text-foreground text-sm font-medium">
                {agentReady ? 'The assistant is ready' : 'Getting the assistant on the line…'}
              </p>
              <p className="text-muted-foreground max-w-xs text-sm">
                Ask about an order by its number, or just describe what you bought.
              </p>
            </div>
          ) : (
            <AgentChatTranscript
              agentState={agent.state}
              messages={messages}
              className="absolute inset-0 **:data-[slot=message-scroller-content]:p-5"
            />
          )}
        </div>
      </section>
    </main>
  );
}
