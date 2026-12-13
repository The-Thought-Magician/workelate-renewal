import { istClock } from './format';
import type { TaskSummary } from './types';

export type Standing = { label: string; tone: 'good' | 'bad' | 'warn' | 'neutral' };

/** One chip for where a task ended up, from its outcome at the latest question the asker could see. */
export function outcomeChip(task: Pick<TaskSummary, 'outcome'>): Standing {
  const o = task.outcome;
  if (!o || o.state === null) return { label: 'no access', tone: 'neutral' };
  if (o.reserved) return o.state === 'late' ? { label: 'closed late', tone: 'warn' } : { label: 'reserved', tone: 'good' };
  if (o.state === 'expired') return { label: 'expired', tone: 'bad' };
  return { label: 'not reserved', tone: 'bad' };
}

/** True for a lot that is a generated ID such as `lotfba62bd77c8c`, not a lot code a person would read out. */
export const isMachineLot = (lot: string | null | undefined): boolean => !!lot && /^lot[0-9a-f]{12}$/.test(lot);

export function placeOf(task: Pick<TaskSummary, 'city' | 'lot' | 'desk' | 'org'>): string {
  const where = task.city ?? task.desk?.split('@')[0] ?? task.org;
  return task.lot && !isMachineLot(task.lot) ? `${task.lot} · ${where}` : where;
}

export function dueOf(task: Pick<TaskSummary, 'due'>): string {
  return task.due ? `due ${istClock(task.due)}` : 'no due time';
}

const haystack = (t: TaskSummary): string =>
  [t.lot, t.city, t.desk, t.owner_name, t.title, t.id, t.org, outcomeChip(t).label].filter(Boolean).join(' ').toLowerCase();

/** Every word of the query must appear somewhere in the task's text. */
export function matchTasks(tasks: readonly TaskSummary[], query: string): TaskSummary[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  return words.length ? tasks.filter((t) => words.every((w) => haystack(t).includes(w))) : [...tasks];
}
