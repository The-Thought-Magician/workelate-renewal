'use client';

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { FileText } from 'lucide-react';
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet';
import { Skeleton } from '@/components/ui/skeleton';
import { istStamp } from '@/lib/format';
import { postJson } from '@/lib/client';
import { cn } from '@/lib/utils';
import type { RecordReply } from '@/lib/types';

const OpenRecord = createContext<(id: string) => void>(() => {});

export function useOpenRecord(): (id: string) => void {
  return useContext(OpenRecord);
}

export function RecordButton({ id, className }: { id: string; className?: string }) {
  const open = useContext(OpenRecord);
  return (
    <button
      type="button"
      onClick={() => open(id)}
      aria-label={`Open record ${id}`}
      className={cn('inline-flex items-center gap-1 rounded border bg-muted px-1.5 py-0.5 font-mono text-xs text-foreground hover:bg-accent hover:text-accent-foreground', className)}
    >
      <FileText className="size-3" aria-hidden="true" />
      {id}
    </button>
  );
}

const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[+-]\d{2}:\d{2}$/;

function cell(value: unknown): ReactNode {
  if (value === null || value === undefined || value === '') return <span className="text-muted-foreground">none</span>;
  if (typeof value === 'string' && ISO.test(value)) return istStamp(value);
  if (typeof value === 'string' && /^x[0-9a-f]{12}$/.test(value)) return <RecordButton id={value} />;
  if (Array.isArray(value)) {
    return value.length ? (
      <span className="flex flex-wrap gap-1">{value.map((v, i) => <span key={i}>{cell(v)}</span>)}</span>
    ) : (
      <span className="text-muted-foreground">none</span>
    );
  }
  if (typeof value === 'object') return <code className="text-xs">{JSON.stringify(value)}</code>;
  const text = String(value);
  return text.includes('\n') ? <pre className="whitespace-pre-wrap font-sans text-sm">{text}</pre> : text;
}

type State = { status: 'loading' } | { status: 'error'; message: string } | { status: 'done'; reply: RecordReply };

export function RecordProvider({ size, question, children }: { size: string; question: string; children: ReactNode }) {
  const [id, setId] = useState<string | null>(null);
  const open = useMemo(() => (next: string) => setId(next), []);
  return (
    <OpenRecord.Provider value={open}>
      {children}
      <Sheet open={id !== null} onOpenChange={(o) => !o && setId(null)}>
        <SheetContent aria-describedby="record-note">
          {id ? <RecordBody key={id} size={size} question={question} id={id} /> : null}
        </SheetContent>
      </Sheet>
    </OpenRecord.Provider>
  );
}

function RecordBody({ size, question, id }: { size: string; question: string; id: string }) {
  const [state, setState] = useState<State>({ status: 'loading' });
  useEffect(() => {
    const abort = new AbortController();
    postJson<RecordReply>('/api/record', { size, question, id }, abort.signal)
      .then((reply) => setState({ status: 'done', reply }))
      .catch((e: Error) => !abort.signal.aborted && setState({ status: 'error', message: e.message }));
    return () => abort.abort();
  }, [size, question, id]);

  return (
    <>
      <div className="flex flex-col gap-1 pr-8">
        <SheetTitle className="font-mono text-base font-semibold">{id}</SheetTitle>
        <SheetDescription id="record-note" className="text-sm text-muted-foreground">
          Fields visible to this question&apos;s viewer at its time.
        </SheetDescription>
      </div>
      {state.status === 'loading' ? (
        <div className="flex flex-col gap-2" role="status" aria-label="Loading record">
          {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-5 w-full" />)}
        </div>
      ) : null}
      {state.status === 'error' ? <p role="alert" className="text-sm text-bad">Could not load the record: {state.message}</p> : null}
      {state.status === 'done' && !state.reply.visible ? (
        <p className="rounded-md border bg-muted p-3 text-sm">This record is not visible to this viewer at this time.</p>
      ) : null}
      {state.status === 'done' && state.reply.visible && state.reply.record ? (
        <>
          <p className="text-sm text-muted-foreground">Table: {state.reply.table}</p>
          <dl className="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-3 gap-y-2 text-sm">
            {Object.entries(state.reply.record).map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-muted-foreground">{k}</dt>
                <dd className="m-0 min-w-0">{cell(v)}</dd>
              </div>
            ))}
          </dl>
        </>
      ) : null}
    </>
  );
}
