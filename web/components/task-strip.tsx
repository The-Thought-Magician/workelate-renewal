'use client';

import { Search } from 'lucide-react';
import { OutcomeChip } from '@/components/task-palette';
import { Button } from '@/components/ui/button';
import { dueOf, placeOf } from '@/lib/tasks';
import type { TaskSummary } from '@/lib/types';

/** The chosen task on one line, with a button to pick another. */
export function TaskStrip({ task, count, onPick }: { task: TaskSummary | undefined; count: number; onPick: () => void }) {
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-xl border bg-card px-4 py-3 lg:px-5" aria-label="Chosen task" role="group">
      {task ? (
        <>
          <span className="text-xl font-semibold" data-testid="task-place">{placeOf(task)}</span>
          <span className="text-base">{task.owner_name ?? 'no owner'}</span>
          <span className="text-base text-muted-foreground">{dueOf(task)}</span>
          <OutcomeChip task={task} />
          <span className="flex items-baseline gap-2 text-sm text-muted-foreground">
            <span>{task.title ?? 'Untitled'}</span>
            <span className="font-mono text-xs">{task.id}</span>
          </span>
        </>
      ) : (
        <span className="text-muted-foreground">Loading tasks</span>
      )}
      <Button variant="outline" className="ml-auto" onClick={onPick}>
        <Search aria-hidden="true" />
        Switch task
        <span className="text-muted-foreground">{count} tasks</span>
      </Button>
    </div>
  );
}
