import { WarningIcon } from '@phosphor-icons/react/dist/ssr';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';

const IN_DEVELOPMENT = process.env.NODE_ENV !== 'production';

export function BackendDown() {
  return (
    <Alert className="w-full">
      <WarningIcon weight="bold" />
      <AlertTitle>Support is temporarily unavailable</AlertTitle>
      <AlertDescription>
        {IN_DEVELOPMENT ? (
          <span>
            The backend isn&apos;t reachable. Start it with{' '}
            <code className="font-mono">uv run uvicorn app.main:app --reload</code> in the backend
            folder, then reload this page.
          </span>
        ) : (
          <span>We&apos;re having trouble connecting. Please try again in a few minutes.</span>
        )}
      </AlertDescription>
    </Alert>
  );
}
