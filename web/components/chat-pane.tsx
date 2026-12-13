'use client';

import { useMemo, useRef, type ReactNode } from 'react';
import {
  AssistantRuntimeProvider,
  ComposerPrimitive,
  MessagePrimitive,
  ThreadPrimitive,
  useAuiState,
  useLocalRuntime,
  type ChatModelAdapter,
} from '@assistant-ui/react';
import { ChevronDown, Cpu, FileText, SendHorizontal, ShieldAlert, Sparkles, User } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import { Skeleton } from '@/components/ui/skeleton';
import { RecordButton } from '@/components/record';
import { postJson } from '@/lib/client';
import { istStamp } from '@/lib/format';
import { who } from '@/lib/answer';
import type { ChatReply, Question } from '@/lib/types';

const SUGGESTIONS = ['Are the buses booked?', "Is the supplier's figure the full increase?", 'Who must act before the cut-off?'];
const ID_TOKEN = /\b([a-z]{1,4}[0-9a-f]{12})\b/g;

function withRecords(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(ID_TOKEN)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    out.push(<RecordButton key={`${at}-${m[1]}`} id={m[1]} className="mx-0.5 align-baseline" />);
    last = at + m[1].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function isReply(value: unknown): value is ChatReply {
  return typeof value === 'object' && value !== null && typeof (value as ChatReply).text === 'string' && Array.isArray((value as ChatReply).guard);
}

function textOf(parts: readonly { type: string; text?: string }[]): string {
  return parts.map((p) => (p.type === 'text' ? p.text ?? '' : '')).join('');
}

function ReplyExtras({ reply }: { reply: ChatReply }) {
  return (
    <div className="mt-2 flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-1.5">
        {reply.model_used ? (
          <Badge tone="accent"><Sparkles aria-hidden="true" />model</Badge>
        ) : (
          <Badge><Cpu aria-hidden="true" />facts only</Badge>
        )}
      </div>
      {reply.guard.length ? (
        <ul className="m-0 flex list-none flex-col gap-1 p-0 text-xs text-warn" aria-label="Guard reasons">
          {reply.guard.map((g) => (
            <li key={g} className="flex items-start gap-1.5">
              <ShieldAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
              {g}
            </li>
          ))}
        </ul>
      ) : null}
      {reply.evidence.length ? (
        <div className="flex flex-wrap items-center gap-1">
          <FileText className="size-3.5 text-muted-foreground" aria-hidden="true" />
          <span className="text-xs text-muted-foreground">Cited</span>
          {reply.evidence.map((id) => <RecordButton key={id} id={id} />)}
        </div>
      ) : null}
      {reply.blocked ? (
        <Collapsible className="rounded-md border bg-muted/50 text-xs">
          <CollapsibleTrigger className="group flex w-full items-center gap-2 px-2 py-1.5 text-left font-medium">
            Blocked model reply (unchecked)
            <ChevronDown className="ml-auto size-3.5 transition-transform group-data-[state=open]:rotate-180" aria-hidden="true" />
          </CollapsibleTrigger>
          <CollapsibleContent className="border-t px-2 py-1.5 text-muted-foreground">{reply.blocked}</CollapsibleContent>
        </Collapsible>
      ) : null}
    </div>
  );
}

function Message({ role, content, custom, error }: { role: string; content: string; custom: unknown; error: string }) {
  const reply = isReply(custom) ? custom : null;
  const mine = role === 'user';
  return (
    <MessagePrimitive.Root className={mine ? 'flex justify-end' : 'flex justify-start'}>
      <div className={mine ? 'max-w-[90%] rounded-lg bg-primary px-3 py-2 text-base text-primary-foreground' : 'max-w-[95%] rounded-lg border bg-card px-3 py-2 text-base'}>
        <span className="sr-only">{mine ? 'You said:' : 'Assistant said:'}</span>
        {mine ? (
          <span className="flex items-start gap-1.5"><User className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />{content}</span>
        ) : (
          <>
            {error ? <span role="alert" className="text-bad">{error}</span> : <p className="m-0 whitespace-pre-wrap">{withRecords(content)}</p>}
            {reply ? <ReplyExtras reply={reply} /> : null}
          </>
        )}
      </div>
    </MessagePrimitive.Root>
  );
}

function Running() {
  const running = useAuiState((s) => s.thread.isRunning);
  if (!running) return null;
  return (
    <div role="status" aria-label="Waiting for the reply" className="flex flex-col gap-1.5 rounded-lg border bg-card p-3">
      <Skeleton className="h-3 w-3/4" />
      <Skeleton className="h-3 w-1/2" />
    </div>
  );
}

export function ChatPane({ size, question, names }: { size: string; question: Question; names: Map<string, string> }) {
  const live = useRef({ size, question });
  live.current = { size, question };
  const session = useRef<Record<string, unknown>>({});

  const adapter = useMemo<ChatModelAdapter>(
    () => ({
      async run({ messages, abortSignal }) {
        const last = messages[messages.length - 1];
        const message = last ? textOf(last.content) : '';
        const reply = await postJson<ChatReply>('/api/chat', { size: live.current.size, question: live.current.question.id, message, session: session.current }, abortSignal);
        session.current = reply.session ?? {};
        return { content: [{ type: 'text', text: reply.text }], metadata: { custom: { ...reply } } };
      },
    }),
    [],
  );
  const runtime = useLocalRuntime(adapter);

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ThreadPrimitive.Root className="flex min-h-0 flex-1 flex-col">
        <p className="m-0 border-b px-4 py-2 text-sm text-muted-foreground">
          Asking as {who(question.viewer, names)} at {istStamp(question.at)}. The conversation lives in this page only.
        </p>
        <ThreadPrimitive.Viewport className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4" aria-live="polite">
          <ThreadPrimitive.Empty>
            <div className="flex flex-col gap-2">
              <p className="m-0 text-base text-muted-foreground">Ask about this stop. Try one of these.</p>
              {SUGGESTIONS.map((s) => (
                <ThreadPrimitive.Suggestion key={s} prompt={s} send className="rounded-lg border bg-card px-3 py-2 text-left text-base hover:bg-accent hover:text-accent-foreground">
                  {s}
                </ThreadPrimitive.Suggestion>
              ))}
            </div>
          </ThreadPrimitive.Empty>
          <ThreadPrimitive.Messages>
            {({ message }) => {
              const status = message.status;
              const error = status?.type === 'incomplete' && status.reason === 'error' ? String((status.error as { message?: string } | undefined)?.message ?? status.error ?? 'The reply failed.') : '';
              return <Message role={message.role} content={textOf(message.content)} custom={message.metadata?.custom} error={error} />;
            }}
          </ThreadPrimitive.Messages>
          <Running />
        </ThreadPrimitive.Viewport>
        <ComposerPrimitive.Root className="flex items-end gap-2 border-t p-3">
          <ComposerPrimitive.Input
            aria-label="Your message"
            placeholder="Ask about this stop"
            maxLength={2000}
            rows={2}
            className="min-h-[2.75rem] w-full min-w-0 resize-none rounded-md border bg-card px-3 py-2 text-base placeholder:text-muted-foreground"
          />
          <ComposerPrimitive.Send aria-label="Send" className="inline-flex size-10 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50">
            <SendHorizontal className="size-4" aria-hidden="true" />
          </ComposerPrimitive.Send>
        </ComposerPrimitive.Root>
      </ThreadPrimitive.Root>
    </AssistantRuntimeProvider>
  );
}
