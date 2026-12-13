'use client';

import { useEffect, useRef, useState } from 'react';
import { Bell, ChevronLeft, ChevronRight, EyeOff, FileText, KeyRound, ListChecks, Lock, Mail, MessageSquare, Pause, Play, ScrollText, Stamp, UserRoundCheck, type LucideIcon } from 'lucide-react';
import { useOpenRecord } from '@/components/record';
import { useReducedMotion, useWidth } from '@/components/use-motion';
import { Button } from '@/components/ui/button';
import { ROLE_LABEL, ROLE_RING, type Role } from '@/lib/role';
import { istClock } from '@/lib/format';
import { LANES, type TimelineRecord, type TimelineStop } from '@/lib/types';
import { LANE_LABEL, axisOf, centredLeft, labelWidth, ms, pack, pct, placeLabels, splitLane, standing, stopLabel, tickLabel, type Axis, type Standing } from '@/lib/timeline';
import { cn } from '@/lib/utils';

const ICON: Record<string, LucideIcon> = {
  mail: Mail,
  documents: FileText,
  signoffs: Stamp,
  policy: ScrollText,
  chat: MessageSquare,
  handoffs: UserRoundCheck,
  access: KeyRound,
  reminders: Bell,
  tasks: ListChecks,
};
const TABLE_WORD: Record<string, string> = {
  mail: 'Mail',
  documents: 'Document',
  signoffs: 'Sign-off',
  policy: 'Policy',
  chat: 'Chat',
  handoffs: 'Handoff',
  access: 'Access',
  reminders: 'Reminder',
  tasks: 'Task',
};
const STANDING_WORD: Record<Standing, string> = {
  visible: 'visible at this stop',
  future: 'not yet visible',
  access: 'hidden: the asker has no access',
  'not in force': 'recorded but not yet in force',
};
const LABEL_W = 112;
const DOT = 28;
const TICK_W = 40;
const ROW = 32;
const STOP_W = 84;
const STOP_H = 54;
const HATCH = 'repeating-linear-gradient(135deg, transparent 0 3px, var(--border) 3px 5px)';

function dotStyle(s: Standing): string {
  switch (s) {
    case 'visible':
      return 'border-primary bg-card text-primary hover:bg-accent';
    case 'future':
      return 'border-dashed border-muted-foreground/60 bg-card text-muted-foreground opacity-35 hover:opacity-80';
    case 'access':
      return 'border-dotted border-muted-foreground text-muted-foreground opacity-80';
    case 'not in force':
      return 'border-dashed border-primary bg-card text-primary opacity-70';
  }
}

type Props = {
  records: TimelineRecord[];
  viewed: ReadonlyMap<string, TimelineRecord> | undefined;
  fresh: ReadonlySet<string>;
  roles: ReadonlyMap<string, Role>;
  stops: TimelineStop[];
  selected: string;
  promise: string | null;
  cutoff: string | null;
  names: ReadonlyMap<string, string>;
  count: number;
  playing: boolean;
  onSelect: (id: string) => void;
  onStep: (by: -1 | 1) => void;
  onPlay: () => void;
};

export function Timeline({ records, viewed, fresh, roles, stops, selected, promise, cutoff, names, count, playing, onSelect, onStep, onPlay }: Props) {
  const axis = axisOf(stops, promise, cutoff, records);
  const track = useRef<HTMLDivElement>(null);
  const band = useRef<HTMLDivElement>(null);
  const width = useWidth(track, 880);
  const reduced = useReducedMotion();
  const open = useOpenRecord();
  const [tip, setTip] = useState<string | null>(null);
  const current = stops.find((s) => s.id === selected);
  const stopAt = current?.at;
  const stopPack = pack(
    stops.map((s) => ({ item: s, at: ms(s.at) })),
    axis,
    width,
    STOP_W + 6,
    STOP_W / 2,
  );
  const selectedAt = current ? pct(ms(current.at), axis) : null;
  useEffect(() => {
    const el = band.current;
    if (!el || selectedAt === null) return;
    const left = LABEL_W + (selectedAt / 100) * (el.scrollWidth - LABEL_W) - el.clientWidth / 2;
    el.scrollTo({ left: Math.max(left, 0), behavior: reduced ? 'auto' : 'smooth' });
  }, [selectedAt, reduced]);
  const outside = records.filter((r) => ms(r.at) < axis.start || ms(r.at) > axis.end).length;

  return (
    <section aria-labelledby="timeline-title" className="flex min-w-0 flex-col gap-3 rounded-xl border bg-card p-4 shadow-xs lg:p-5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 id="timeline-title" className="m-0 text-xl font-semibold">Timeline</h2>
        <p className="m-0 text-sm text-muted-foreground">
          What was recorded, by lane. Pick a clock stop to see what that question could see.
          {count > records.length ? ` Showing the latest ${records.length} of ${count} records.` : ''}
        </p>
        <div className="ml-auto flex items-center gap-1.5" role="group" aria-label="Stepping">
          <Button variant="outline" size="icon" onClick={() => onStep(-1)} aria-label="Previous stop"><ChevronLeft aria-hidden="true" /></Button>
          <Button variant={playing ? 'default' : 'outline'} onClick={onPlay} aria-pressed={playing}>
            {playing ? <Pause aria-hidden="true" /> : <Play aria-hidden="true" />}
            {playing ? 'Pause' : 'Play'}
          </Button>
          <Button variant="outline" size="icon" onClick={() => onStep(1)} aria-label="Next stop"><ChevronRight aria-hidden="true" /></Button>
        </div>
      </div>

      <div ref={band} className="overflow-x-auto overflow-y-visible pb-2" data-testid="timeline-scroll">
        <div className="relative min-w-[40rem] lg:min-w-0">
          <div className="flex">
            <div className="sticky left-0 z-20 w-28 shrink-0 bg-card" />
            <div ref={track} className="relative h-[4.25rem] min-w-0 flex-1">
              <Markers axis={axis} width={width} promise={promise} cutoff={cutoff} />
              {axis.ticks.map((t) => (
                <span key={t} className="absolute bottom-0 whitespace-nowrap text-sm tabular-nums text-muted-foreground" style={{ left: centredLeft((pct(t, axis) / 100) * width, TICK_W, width) }}>
                  {tickLabel(t)}
                </span>
              ))}
            </div>
          </div>

          <div className="relative">
            <Overlay axis={axis} promise={promise} cutoff={cutoff} stopAt={stopAt} />
            <div className="flex">
              <div className="sticky left-0 z-20 flex w-28 shrink-0 items-center bg-card pr-2 text-sm font-medium">Asked</div>
              <div role="group" aria-label="Clock stops" className="relative min-w-0 flex-1" style={{ height: stopPack.rows * (STOP_H + 6) + 6 }}>
                {stopPack.placed.map(({ item: s, x, row }) => {
                  const on = s.id === selected;
                  return (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => onSelect(s.id)}
                      aria-label={`Clock stop ${stopLabel(s, names)}${s.allowed ? '' : ', no access'}`}
                      aria-current={on ? 'step' : undefined}
                      data-stop={s.id}
                      className={cn(
                        'absolute z-10 flex -translate-x-1/2 flex-col items-center justify-center rounded-xl border-2 px-1 leading-tight',
                        on ? 'border-primary bg-primary text-primary-foreground shadow-md' : 'bg-card hover:bg-accent',
                        !s.allowed && !on && 'border-dashed',
                      )}
                      style={{ left: `${x}%`, top: row * (STOP_H + 6) + 6, width: STOP_W, height: STOP_H }}
                    >
                      <span className="text-lg font-semibold tabular-nums">{istClock(s.at)}</span>
                      <span className="flex max-w-full items-center gap-1 text-xs">
                        {!s.allowed ? <Lock className="size-3 shrink-0" aria-hidden="true" /> : null}
                        <span className="truncate">{(s.name ?? names.get(s.viewer) ?? 'Unknown').split(' ')[0]}</span>
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            {LANES.map((lane) => {
              const split = splitLane(records, lane, axis);
              const { placed, rows } = pack(split.inside.map((r) => ({ item: r, at: ms(r.at) })), axis, width, DOT + 2, DOT / 2);
              return (
                <div key={lane} className="flex border-t" role="group" aria-label={`${LANE_LABEL[lane]} lane`}>
                  <div className="sticky left-0 z-20 flex w-28 shrink-0 flex-col justify-center bg-card pr-2">
                    <span className="text-sm font-medium">{LANE_LABEL[lane]}</span>
                    {split.before ? <span className="text-xs text-muted-foreground">{split.before} before {tickLabel(axis.start)}</span> : null}
                    {split.after ? <span className="text-xs text-muted-foreground">{split.after} after {tickLabel(axis.end)}</span> : null}
                  </div>
                  <div className="relative min-w-0 flex-1" style={{ height: rows * ROW + 12 }}>
                    {placed.map(({ item: r, x, row }) => {
                      const st = standing(r, viewed, stopAt);
                      const Icon = st === 'access' ? EyeOff : ICON[r.table] ?? FileText;
                      const showTip = tip === r.id;
                      return (
                        <div
                          key={r.id}
                          className="absolute -translate-x-1/2"
                          style={{ left: `${x}%`, top: row * ROW + 6, zIndex: showTip ? 40 : 10 }}
                          onMouseEnter={() => setTip(r.id)}
                          onMouseLeave={() => setTip((t) => (t === r.id ? null : t))}
                          onFocus={() => setTip(r.id)}
                          onBlur={() => setTip((t) => (t === r.id ? null : t))}
                        >
                          <button
                            type="button"
                            onClick={() => open(r.id)}
                            aria-label={`${r.summary}${st === 'visible' ? (roles.has(r.id) ? `, ${ROLE_LABEL[roles.get(r.id)!].toLowerCase()}` : '') : `, ${STANDING_WORD[st]}`}`}
                            aria-describedby={showTip ? 'timeline-tip' : undefined}
                            data-record={r.id}
                            data-standing={st}
                            data-role={st === 'visible' ? roles.get(r.id) : undefined}
                            className={cn(
                              'flex items-center justify-center rounded-full border-2 transition-colors',
                              dotStyle(st),
                              st === 'visible' && roles.has(r.id) && ROLE_RING[roles.get(r.id)!],
                              fresh.has(r.id) && st === 'visible' && !reduced && 'anim-pop',
                            )}
                            style={{ width: DOT, height: DOT, backgroundImage: st === 'access' ? HATCH : undefined }}
                          >
                            <Icon className="size-3.5" aria-hidden="true" />
                          </button>
                          {showTip ? <Tip record={r} standing={st} at={x} role={roles.get(r.id)} /> : null}
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <Legend outside={outside} start={axis.start} end={axis.end} />
    </section>
  );
}

function Markers({ axis, width, promise, cutoff }: { axis: Axis; width: number; promise: string | null; cutoff: string | null }) {
  const items = [
    { key: 'Promise due', at: promise },
    { key: 'Cut-off', at: cutoff },
  ].flatMap((m) => {
    if (!m.at) return [];
    const x = pct(ms(m.at), axis);
    if (x < 0 || x > 100) return [];
    const text = `${m.key} ${istClock(m.at)}`;
    return [{ key: text, at: (x / 100) * width, w: labelWidth(text) }];
  });
  const { boxes } = placeLabels(items, width);
  return (
    <>
      {boxes.map((b) => (
        <span key={b.key} className="absolute whitespace-nowrap text-sm font-semibold text-primary" style={{ left: b.left, top: b.row * 24 }}>
          {b.key}
        </span>
      ))}
    </>
  );
}

function Overlay({ axis, promise, cutoff, stopAt }: { axis: Axis; promise: string | null; cutoff: string | null; stopAt: string | undefined }) {
  const line = (at: string | null, dashed: boolean, key: string) =>
    at && pct(ms(at), axis) >= 0 && pct(ms(at), axis) <= 100 ? (
      <span
        key={key}
        data-marker={key}
        className={cn('absolute inset-y-0 w-0 border-l-2 border-primary', dashed && 'border-dashed')}
        style={{ left: `${pct(ms(at), axis)}%` }}
      />
    ) : null;
  const now = stopAt ? Math.min(Math.max(pct(ms(stopAt), axis), 0), 100) : 100;
  return (
    <div className="pointer-events-none absolute inset-y-0 left-28 right-0" aria-hidden="true">
      <span data-testid="future-shade" className="absolute inset-y-0 right-0 bg-muted/50" style={{ left: `${now}%`, backgroundImage: HATCH }} />
      {line(promise, true, 'promise')}
      {line(cutoff, false, 'cutoff')}
      {stopAt ? <span className="absolute inset-y-0 w-0 border-l border-foreground/50" style={{ left: `${now}%` }} /> : null}
    </div>
  );
}

function Tip({ record, standing: st, at, role }: { record: TimelineRecord; standing: Standing; at: number; role: Role | undefined }) {
  const align = at < 18 ? 'left-0' : at > 82 ? 'right-0' : 'left-1/2 -translate-x-1/2';
  return (
    <div id="timeline-tip" role="tooltip" className={cn('absolute bottom-full z-50 mb-2 w-72 rounded-lg border bg-card p-3 text-sm leading-snug text-card-foreground shadow-lg', align)}>
      <p className="m-0 mb-1 text-xs font-medium text-muted-foreground">
        {TABLE_WORD[record.table] ?? record.table}, {istClock(record.at)} IST, {STANDING_WORD[st]}{st === 'visible' && role ? `, ${ROLE_LABEL[role].toLowerCase()}` : ''}
      </p>
      <p className="m-0">{record.summary}</p>
    </div>
  );
}

function Legend({ outside, start, end }: { outside: number; start: number; end: number }) {
  const sample = (cls: string, style?: React.CSSProperties) => <span className={cn('inline-block size-4 rounded-full border-2', cls)} style={style} aria-hidden="true" />;
  return (
    <ul className="m-0 flex list-none flex-wrap items-center gap-x-5 gap-y-1.5 p-0 text-sm text-muted-foreground" aria-label="Legend">
      <li className="flex items-center gap-1.5">{sample(dotStyle('visible'))}Visible at the stop</li>
      <li className="flex items-center gap-1.5">{sample(dotStyle('future'))}Not yet visible</li>
      <li className="flex items-center gap-1.5">{sample(dotStyle('access'), { backgroundImage: HATCH })}Hidden: no access</li>
      <li className="flex items-center gap-1.5">{sample(dotStyle('not in force'))}Recorded, not in force</li>
      <li className="flex items-center gap-1.5">{sample(ROLE_RING.used)}{ROLE_LABEL.used}</li>
      <li className="flex items-center gap-1.5">{sample(ROLE_RING.other)}{ROLE_LABEL.other}</li>
      <li className="flex items-center gap-1.5">{sample(ROLE_RING.rejected)}{ROLE_LABEL.rejected}</li>
      <li className="flex items-center gap-1.5"><span className="inline-block h-4 w-0 border-l-2 border-dashed border-primary" aria-hidden="true" />Promise due</li>
      <li className="flex items-center gap-1.5"><span className="inline-block h-4 w-0 border-l-2 border-primary" aria-hidden="true" />Cut-off</li>
      {outside ? <li>{outside} records fall outside {tickLabel(start)} to {tickLabel(end)}</li> : null}
      <li className="ml-auto hidden sm:block">Left and right arrows move between stops</li>
    </ul>
  );
}
