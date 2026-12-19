import { WelcomeView } from '@/components/app/welcome-view';

export default function Page() {
  return (
    <main className="grid h-svh grid-cols-1 place-content-center">
      <WelcomeView disabled />
    </main>
  );
}
