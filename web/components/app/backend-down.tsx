import { WarningIcon } from '@phosphor-icons/react/dist/ssr';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';

export function BackendDown() {
  return (
    <Alert className="w-full max-w-sm">
      <WarningIcon weight="bold" />
      <AlertTitle>The backend isn&apos;t reachable</AlertTitle>
      <AlertDescription>
        Start it with <code className="font-mono">uv run uvicorn app.main:app --reload</code> in the
        backend folder, then reload this page.
      </AlertDescription>
    </Alert>
  );
}
