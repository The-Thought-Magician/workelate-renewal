'use client';

import { ArrowRight } from 'lucide-react';
import { istClock } from '@/lib/format';
import type { Change } from '@/lib/story';
import type { TimelineStop } from '@/lib/types';
import { cn } from '@/lib/utils';

/** What changed at the chosen stop, with the earlier stop it is compared with. */
export function ChangedStrip({ stop, previous, changes, noAccess, animate }: { stop: TimelineStop | undefined; previous: TimelineStop | undefined; changes: Change[]; noAccess: boolean; animate: boolean }) {
  if (!stop) return null;
  const head = noAccess ? `No access at ${istClock(stop.at)}` : previous ? `Changed at ${istClock(stop.at)}` : `First stop at ${istClock(stop.at)}`;
  return (
    <div key={stop.id} role="status" aria-label="Changes at this stop" className={cn('flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border bg-card px-4 py-3 lg:px-5', animate && 'anim-rise')}>
      <span className="text-base font-semibold">{head}</span>
      {noAccess ? <span className="text-muted-foreground">The asker cannot see this task, so nothing is shown.</span> : null}
      {!noAccess && previous && !changes.length ? <span className="text-muted-foreground">Nothing in the headline answers changed since {istClock(previous.at)}.</span> : null}
      {!noAccess && !previous ? <span className="text-muted-foreground">Nothing earlier to compare with.</span> : null}
      <ul className="m-0 flex list-none flex-wrap gap-2 p-0" aria-label="Headline changes">
        {changes.map((c, i) => (
          <li
            key={c.key}
            className={cn('flex items-center gap-2 rounded-lg border bg-accent px-3 py-1.5 text-base text-accent-foreground', animate && 'anim-rise')}
            style={animate ? { animationDelay: `${i * 90}ms` } : undefined}
          >
            <span className="text-sm text-muted-foreground">{c.label}</span>
            <span className="line-through decoration-bad/60">{c.from}</span>
            <ArrowRight className="size-4" aria-label="changed to" role="img" />
            <strong>{c.to}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}
