'use client';

import { type ChangeEvent, type FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import {
  CircleNotchIcon,
  FilePdfIcon,
  KeyIcon,
  LockSimpleIcon,
  TrashIcon,
  UploadSimpleIcon,
} from '@phosphor-icons/react';
import { AdminRefunds } from '@/components/app/admin-refunds';
import { Button } from '@/components/ui/button';
import { formatDay } from '@/lib/format';
import { cn } from '@/lib/shadcn/utils';

interface Document {
  id: string;
  title: string;
  filename: string;
  pages: number;
  passages: number;
  source: 'sample' | 'upload';
  created_at: string;
}

// Kept for this browser tab only, so closing the tab signs you out.
const KEY_STORAGE = 'meridian-admin-key';

async function detail(response: Response, fallback: string): Promise<string> {
  try {
    const body = await response.json();
    return typeof body.detail === 'string' ? body.detail : fallback;
  } catch {
    return fallback;
  }
}

export function AdminDocuments() {
  const [key, setKey] = useState<string | null>(null);
  const [documents, setDocuments] = useState<Document[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const load = useCallback(async (adminKey: string) => {
    setError(null);
    try {
      const response = await fetch('/api/admin/documents', {
        headers: { Authorization: `Bearer ${adminKey}` },
        cache: 'no-store',
      });
      if (response.status === 401) {
        sessionStorage.removeItem(KEY_STORAGE);
        setKey(null);
        setError('That admin key isn’t right.');
        return;
      }
      if (!response.ok) throw new Error(String(response.status));
      sessionStorage.setItem(KEY_STORAGE, adminKey);
      setKey(adminKey);
      setDocuments(await response.json());
    } catch {
      setError('We couldn’t reach the backend just now. Please try again.');
    }
  }, []);

  useEffect(() => {
    const saved = sessionStorage.getItem(KEY_STORAGE);
    if (saved) load(saved);
  }, [load]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const entered = new FormData(event.currentTarget).get('key');
    if (typeof entered === 'string' && entered.trim()) {
      setBusy('sign-in');
      await load(entered.trim());
      setBusy(null);
    }
  }

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file || !key) return;
    setBusy('upload');
    setError(null);
    try {
      const body = new FormData();
      body.append('file', file);
      const response = await fetch('/api/admin/documents', {
        method: 'POST',
        headers: { Authorization: `Bearer ${key}` },
        body,
      });
      if (!response.ok) {
        setError(await detail(response, 'That file couldn’t be added.'));
      } else {
        await load(key);
      }
    } catch {
      setError('The upload didn’t reach the backend. Please try again.');
    } finally {
      setBusy(null);
    }
  }

  async function remove(document: Document) {
    if (!key) return;
    setBusy(document.id);
    setError(null);
    try {
      const response = await fetch(`/api/admin/documents/${document.id}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${key}` },
      });
      if (!response.ok) {
        setError(await detail(response, 'That document couldn’t be removed.'));
      } else {
        setDocuments((current) => current?.filter((d) => d.id !== document.id) ?? null);
      }
    } catch {
      setError('We couldn’t reach the backend just now. Please try again.');
    } finally {
      setBusy(null);
    }
  }

  if (!key) {
    return (
      <form
        onSubmit={signIn}
        className="bg-card mx-auto flex max-w-md flex-col gap-4 rounded-2xl border p-6 shadow-xs sm:p-8"
      >
        <span className="bg-primary/10 text-primary flex size-11 items-center justify-center rounded-xl">
          <LockSimpleIcon size={22} weight="bold" />
        </span>
        <div>
          <h1 className="text-foreground text-xl font-semibold tracking-tight">Admin</h1>
          <p className="text-muted-foreground pt-1 text-sm leading-relaxed">
            Enter the admin key to review large refunds and manage the PDFs the assistant answers
            from. It&apos;s the <code className="font-mono text-xs">ADMIN_API_KEY</code> set on the
            backend.
          </p>
        </div>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          Admin key
          <input
            name="key"
            type="password"
            autoComplete="off"
            required
            className="bg-card border-input focus-visible:border-primary focus-visible:ring-primary/15 h-11 rounded-lg border px-3.5 font-normal outline-none focus-visible:ring-4"
          />
        </label>
        {error && (
          <p className="text-destructive text-sm" role="alert">
            {error}
          </p>
        )}
        <Button type="submit" size="lg" disabled={busy === 'sign-in'} className="rounded-xl">
          {busy === 'sign-in' ? <CircleNotchIcon className="animate-spin" /> : <KeyIcon />}
          Continue
        </Button>
      </form>
    );
  }

  return (
    <div className="flex flex-col gap-10">
      <AdminRefunds adminKey={key} />
      <div className="flex flex-col gap-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="text-foreground text-lg font-semibold tracking-tight">
              Policy documents
            </h2>
            <p className="text-muted-foreground max-w-xl pt-1.5 text-sm leading-relaxed">
              The assistant answers policy questions only from these PDFs, and names the one it
              used. A new PDF can be asked about straight away.
            </p>
          </div>
          <div className="flex shrink-0 gap-2">
            <Button
              variant="ghost"
              onClick={() => {
                sessionStorage.removeItem(KEY_STORAGE);
                setKey(null);
                setDocuments(null);
              }}
            >
              Sign out
            </Button>
            <Button onClick={() => fileInput.current?.click()} disabled={busy === 'upload'}>
              {busy === 'upload' ? (
                <CircleNotchIcon className="animate-spin" />
              ) : (
                <UploadSimpleIcon weight="bold" />
              )}
              {busy === 'upload' ? 'Reading the PDF…' : 'Upload a PDF'}
            </Button>
            <input
              ref={fileInput}
              type="file"
              accept="application/pdf,.pdf"
              className="hidden"
              onChange={upload}
            />
          </div>
        </div>

        {error && (
          <p
            className="border-destructive/30 bg-destructive/5 text-destructive rounded-lg border px-4 py-3 text-sm"
            role="alert"
          >
            {error}
          </p>
        )}

        <section className="bg-card overflow-hidden rounded-2xl border shadow-xs">
          {documents === null ? (
            <p className="text-muted-foreground px-5 py-10 text-center text-sm">Loading…</p>
          ) : (
            <ul className="divide-y">
              {documents.map((document) => (
                <li key={document.id} className="flex items-center gap-4 px-5 py-4">
                  <span className="bg-muted text-foreground/70 flex size-10 shrink-0 items-center justify-center rounded-lg">
                    <FilePdfIcon size={22} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-foreground truncate text-sm font-medium">{document.title}</p>
                    <p className="text-muted-foreground truncate text-xs">
                      {document.filename} · {document.pages}{' '}
                      {document.pages === 1 ? 'page' : 'pages'} · {document.passages}{' '}
                      {document.passages === 1 ? 'passage' : 'passages'} · added{' '}
                      {formatDay(document.created_at)}
                    </p>
                  </div>
                  {document.source === 'sample' ? (
                    <span className="bg-muted text-muted-foreground rounded-full px-2.5 py-1 text-xs font-medium">
                      Sample
                    </span>
                  ) : (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => remove(document)}
                      disabled={busy === document.id}
                      className={cn('text-muted-foreground hover:text-destructive')}
                      aria-label={`Remove ${document.title}`}
                    >
                      {busy === document.id ? (
                        <CircleNotchIcon className="animate-spin" />
                      ) : (
                        <TrashIcon />
                      )}
                      Remove
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
        <p className="text-muted-foreground text-xs">
          PDFs with selectable text, up to 5 MB and 40 pages. The sample policies ship with the
          project and can&apos;t be removed.
        </p>
      </div>
    </div>
  );
}
