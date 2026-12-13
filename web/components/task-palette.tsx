'use client';

import { useMemo, useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Command, CommandDialog, CommandEmpty, CommandInput, CommandItem, CommandList } from '@/components/ui/command';
import { dueOf, matchTasks, outcomeChip, placeOf } from '@/lib/tasks';
import type { TaskSummary } from '@/lib/types';

const SHOWN = 50;

export function OutcomeChip({ task }: { task: Pick<TaskSummary, 'outcome'> }) {
  const chip = outcomeChip(task);
  return <Badge tone={chip.tone}>{chip.label}</Badge>;
}

export function TaskPalette({ open, onOpenChange, tasks, onPick }: { open: boolean; onOpenChange: (open: boolean) => void; tasks: TaskSummary[]; onPick: (id: string) => void }) {
  const [query, setQuery] = useState('');
  const found = useMemo(() => matchTasks(tasks, query), [tasks, query]);
  const shown = found.slice(0, SHOWN);
  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} title="Search tasks">
      <Command shouldFilter={false} label="Search tasks">
        <CommandInput value={query} onValueChange={setQuery} placeholder="Search by lot, city, owner, outcome or ID" aria-label="Search tasks" />
        <p className="m-0 border-b px-4 py-2 text-sm text-muted-foreground" role="status">
          {found.length === tasks.length ? `${tasks.length} tasks` : `${found.length} of ${tasks.length} tasks match`}
          {found.length > SHOWN ? `, showing the first ${SHOWN}` : ''}
        </p>
        <CommandList>
          <CommandEmpty>No task matches.</CommandEmpty>
          {shown.map((t) => (
            <CommandItem
              key={`${t.org}:${t.id}`}
              value={`${t.org}:${t.id}`}
              onSelect={() => {
                onPick(t.id);
                onOpenChange(false);
                setQuery('');
              }}
            >
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="text-base font-semibold">{placeOf(t)}</span>
                <span>{t.owner_name ?? 'no owner'}</span>
                <span className="text-muted-foreground">{dueOf(t)}</span>
                <OutcomeChip task={t} />
              </span>
              <span className="flex flex-wrap items-baseline gap-x-2 text-xs text-muted-foreground">
                <span>{t.title ?? 'Untitled'}</span>
                <span className="font-mono text-[0.7rem]">{t.id}</span>
              </span>
            </CommandItem>
          ))}
        </CommandList>
      </Command>
    </CommandDialog>
  );
}
