'use client';

import { useTheme } from 'next-themes';
import { AnimatePresence, motion } from 'motion/react';
import { useAgent, useSessionContext } from '@livekit/components-react';
import { AgentSessionView_01 } from '@/components/agents-ui/blocks/agent-session-view-01';

const VIEW_MOTION_PROPS = {
  variants: {
    visible: {
      opacity: 1,
    },
    hidden: {
      opacity: 0,
    },
  },
  initial: 'hidden',
  animate: 'visible',
  exit: 'hidden',
  transition: {
    duration: 0.5,
    ease: 'linear',
  },
} as const;

const MotionSessionView = motion.create(AgentSessionView_01);

export function ViewController() {
  const { isConnected } = useSessionContext();
  const agent = useAgent();
  const { resolvedTheme } = useTheme();

  return (
    <AnimatePresence mode="wait">
      {!isConnected && (
        <motion.p
          key="connecting"
          {...VIEW_MOTION_PROPS}
          className="shimmer shimmer-duration-2000 text-muted-foreground text-sm"
        >
          Connecting your call…
        </motion.p>
      )}
      {isConnected && (
        <MotionSessionView
          key="session-view"
          {...VIEW_MOTION_PROPS}
          preConnectMessage={
            agent.isConnected ? 'Agent is listening, ask it a question' : 'Waiting for agent'
          }
          controls={{
            leave: true,
            microphone: true,
            chat: true,
            camera: false,
            screenShare: false,
          }}
          defaultChatOpen
          isPreConnectBufferEnabled={true}
          themeMode={resolvedTheme === 'dark' ? 'dark' : 'light'}
          className="fixed inset-0"
        />
      )}
    </AnimatePresence>
  );
}
