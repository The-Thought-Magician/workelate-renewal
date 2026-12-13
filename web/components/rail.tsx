'use client';

import { useDeferredValue, useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { Search } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { Skeleton } from '@/components/ui/skeleton';
import { istClock, istStamp } from '@/lib/format';
import { who } from '@/lib/answer';
import type { Question, TaskSummary } from '@/lib/types';
import { cn } from '@/lib/utils';

const TASK_CAP = 50;
export const SIZE_LABEL: Record<string, string> = { '1000': 'Pilot 1,000', '10000': 'Rollout 10,000' };

type Props = {
  size: string;
  onSize: (size: string) => void;
  tasks: TaskSummary[] | null;
  task: string;
  onTask: (task: string) => void;
  stops: Question[];
  qid: string;
  onStop: (id: string) => void;
  changed: Map<string, boolean>;
  denied: Set<string>;
  names: Map<string, string>;
  error: string;
};

export function Rail({ size, onSize, tasks, task, onTask, stops, qid, onStop, changed, denied, names, error }: Props) {
  const [search, setSearch] = useState('');
  const list = useRef<HTMLOListElement>(null);
  const deferred = useDeferredValue(search);
  const matches = useMemo(() => {
    const needle = deferred.trim().toLowerCase();
    if (!needle) return tasks ?? [];
    return (tasks ?? []).filter((t) => [t.title, t.org, t.owner_name, t.id].some((v) => v?.toLowerCase().includes(needle)));
  }, [tasks, deferred]);
  const shown = matches.slice(0, TASK_CAP);

  useEffect(() => {
    document.querySelector('[data-task-list] [aria-current="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [task, tasks]);

  function keys(e: KeyboardEvent<HTMLOListElement>) {
    const index = stops.findIndex((s) => s.id === qid);
    const to = e.key === 'ArrowDown' ? index + 1 : e.key === 'ArrowUp' ? index - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? stops.length - 1 : null;
    if (to === null || !stops.length) return;
    e.preventDefault();
    const target = stops[Math.max(0, Math.min(stops.length - 1, to))];
    onStop(target.id);
    list.current?.querySelector<HTMLButtonElement>(`[data-stop="${target.id}"]`)?.focus();
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-4">
      <div role="group" aria-label="Company size" className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-1">
        {Object.entries(SIZE_LABEL).map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={size === value}
            onClick={() => onSize(value)}
            className="h-8 rounded-md px-2 text-sm font-medium text-muted-foreground transition-colors aria-pressed:bg-card aria-pressed:text-foreground aria-pressed:shadow-xs"
          >
            {label}
          </button>
        ))}
      </div>

      <section aria-labelledby="tasks-title" className="flex flex-col gap-2">
        <h2 id="tasks-title" className="m-0 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Tasks</h2>
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-muted-foreground" aria-hidden="true" />
          <Input type="search" aria-label="Search tasks" placeholder="Search tasks" value={search} onChange={(e) => setSearch(e.target.value)} className="pl-8" />
        </div>
        {error ? <p role="alert" className="m-0 text-sm text-bad">Could not load questions: {error}</p> : null}
        {!tasks && !error ? (
          <div className="flex flex-col gap-2" role="status" aria-label="Loading tasks">
            {[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-8 w-full" />)}
          </div>
        ) : null}
        {tasks ? (
          <>
            <p className="m-0 text-xs text-muted-foreground" aria-live="polite">
              {matches.length > TASK_CAP ? `Showing the first ${TASK_CAP} of ${matches.length} tasks. Type to narrow the list.` : `${matches.length} ${matches.length === 1 ? 'task' : 'tasks'}`}
            </p>
            <ul className="m-0 flex max-h-72 list-none flex-col gap-0.5 overflow-y-auto p-0" aria-label="Tasks" data-task-list>
              {shown.map((t) => (
                <li key={`${t.org}-${t.id}`}>
                  <button
                    type="button"
                    aria-current={t.id === task ? 'true' : undefined}
                    onClick={() => onTask(t.id)}
                    className={cn('flex w-full flex-col gap-0.5 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent', t.id === task && 'bg-accent text-accent-foreground')}
                  >
                    <span className="font-medium leading-snug">{t.title ?? t.id}</span>
                    <span className="text-xs text-muted-foreground">
                      {[t.org, t.owner_name, t.due ? `due ${istStamp(t.due)}` : null, `${t.questions} ${t.questions === 1 ? 'question' : 'questions'}`].filter(Boolean).join(' · ')}
                    </span>
                    <span className="font-mono text-[11px] text-muted-foreground">{t.id}</span>
                  </button>
                </li>
              ))}
              {!shown.length ? <li className="px-2 py-1.5 text-sm text-muted-foreground">No task matches.</li> : null}
            </ul>
          </>
        ) : null}
      </section>

      <section aria-labelledby="stops-title" className="flex flex-col gap-2">
        <h2 id="stops-title" className="m-0 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Clock stops</h2>
        {!tasks && !error ? (
          <div className="flex flex-col gap-2" role="status" aria-label="Loading clock stops">
            {[0, 1, 2].map((i) => <Skeleton key={i} className="h-10 w-full" />)}
          </div>
        ) : null}
        <ol ref={list} onKeyDown={keys} aria-label="Clock stops of this task, in time order" className="relative m-0 flex list-none flex-col gap-1 p-0 before:absolute before:bottom-4 before:left-[0.9rem] before:top-4 before:w-px before:bg-border">
          {stops.map((s) => {
            const active = s.id === qid;
            return (
              <li key={s.id} className="relative">
                <button
                  type="button"
                  data-stop={s.id}
                  aria-current={active ? 'step' : undefined}
                  tabIndex={active || (!qid && s === stops[0]) ? 0 : -1}
                  onClick={() => onStop(s.id)}
                  className={cn('flex w-full items-center gap-3 rounded-md py-1.5 pl-1 pr-2 text-left text-sm hover:bg-accent', active && 'bg-accent text-accent-foreground')}
                >
                  <span
                    aria-hidden="true"
                    className={cn('z-10 flex size-5 shrink-0 items-center justify-center rounded-full border-2 bg-card', active ? 'border-primary' : 'border-border')}
                  >
                    {changed.get(s.id) ? <span className="size-2 rounded-full bg-primary" /> : null}
                  </span>
                  <span className="flex min-w-0 flex-col">
                    <span className="font-medium tabular-nums">{istClock(s.at)} IST</span>
                    <span className="text-xs text-muted-foreground">
                      {names.has(s.viewer) ? `${who(s.viewer, names)} ` : ''}
                      <span className="font-mono text-[11px]">{s.viewer}</span>
                      {denied.has(s.id) ? ', no access' : ''}
                    </span>
                  </span>
                  {changed.get(s.id) ? <span className="sr-only">This stop changed something</span> : null}
                </button>
              </li>
            );
          })}
        </ol>
      </section>
    </div>
  );
}
