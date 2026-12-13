'use client';

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { CheckCircle2, CircleSlash, FileText, MinusCircle } from 'lucide-react';
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet';
import { Skeleton } from '@/components/ui/skeleton';
import { istStamp } from '@/lib/format';
import { rejectionOf } from '@/lib/answer';
import { ROLE_LABEL, type Role } from '@/lib/role';
import { postJson } from '@/lib/client';
import { cn } from '@/lib/utils';
import type { RecordReply, Rejected } from '@/lib/types';

const OpenRecord = createContext<(id: string) => void>(() => {});
const Roles = createContext<ReadonlyMap<string, Role>>(new Map());

const NO_ROLES: ReadonlyMap<string, Role> = new Map();
const ROLE_ICON = { used: CheckCircle2, rejected: CircleSlash, other: MinusCircle };
const ROLE_CHIP: Record<Role, string> = {
  used: 'border-good/60 bg-good/10 text-good hover:bg-good/20',
  rejected: 'border-bad/60 bg-bad/10 text-bad hover:bg-bad/20',
  other: 'border-warn/60 bg-warn/10 text-warn hover:bg-warn/20',
};
const ROLE_BANNER: Record<Role, string> = {
  used: 'border-good/40 bg-good/10 text-good',
  rejected: 'border-bad/40 bg-bad/10 text-bad',
  other: 'border-warn/40 bg-warn/10 text-warn',
};

export function useOpenRecord(): (id: string) => void {
  return useContext(OpenRecord);
}

export function RecordButton({ id, className }: { id: string; className?: string }) {
  const open = useContext(OpenRecord);
  const role = useContext(Roles).get(id);
  const Icon = role ? ROLE_ICON[role] : FileText;
  return (
    <button
      type="button"
      onClick={() => open(id)}
      aria-label={`Open record ${id}`}
      title={role ? ROLE_LABEL[role] : undefined}
      data-role={role}
      className={cn('inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-xs', role ? ROLE_CHIP[role] : 'bg-muted text-foreground hover:bg-accent hover:text-accent-foreground', className)}
    >
      <Icon className="size-3" aria-hidden="true" />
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

export function RecordProvider({ size, question, rejected, roles, children }: { size: string; question: string; rejected?: ReadonlyMap<string, Rejected>; roles?: ReadonlyMap<string, Role>; children: ReactNode }) {
  const [id, setId] = useState<string | null>(null);
  const open = useMemo(() => (next: string) => setId(next), []);
  return (
    <OpenRecord.Provider value={open}>
      <Roles.Provider value={roles ?? NO_ROLES}>
      {children}
      <Sheet open={id !== null} onOpenChange={(o) => !o && setId(null)}>
        <SheetContent aria-describedby="record-note">
          {id ? <RecordBody key={id} size={size} question={question} id={id} rejected={rejected?.get(id)} /> : null}
        </SheetContent>
      </Sheet>
      </Roles.Provider>
    </OpenRecord.Provider>
  );
}

function RecordBody({ size, question, id, rejected }: { size: string; question: string; id: string; rejected: Rejected | undefined }) {
  const rejection = rejected ? rejectionOf(rejected) : null;
  const role = useContext(Roles).get(id);
  const RoleIcon = role ? ROLE_ICON[role] : null;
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
          {role && RoleIcon ? (
            <p role={role === 'rejected' ? 'alert' : 'status'} data-testid="role-banner" data-role={role} className={cn('m-0 flex items-start gap-2 rounded-md border p-3 text-sm font-medium', ROLE_BANNER[role])}>
              <RoleIcon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <span>{role === 'rejected' && rejection ? rejection.banner : role === 'used' ? 'Used as evidence: this record decides the answer.' : role === 'other' ? 'Valid but not deciding: the engine saw this record and did not use it for the answer.' : ROLE_LABEL[role]}</span>
            </p>
          ) : null}
          <p className="text-sm text-muted-foreground">Table: {state.reply.table}</p>
          <dl className="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-3 gap-y-2 text-sm">
            {Object.entries(state.reply.record).map(([k, v]) => (
              <div key={k} className="contents" data-fault={rejection?.fields.includes(k) ? 'true' : undefined}>
                <dt className={cn('text-muted-foreground', rejection?.fields.includes(k) && 'font-semibold text-bad')}>{k}</dt>
                <dd className={cn('m-0 min-w-0', rejection?.fields.includes(k) && 'font-semibold text-bad')}>{cell(v)}</dd>
              </div>
            ))}
          </dl>
        </>
      ) : null}
    </>
  );
}
