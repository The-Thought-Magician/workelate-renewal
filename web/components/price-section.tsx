'use client';

import { Person } from '@/components/people';
import { RecordButton } from '@/components/record';
import { Badge } from '@/components/ui/badge';
import { Card, CardTitle } from '@/components/ui/card';
import { inr, percent } from '@/lib/format';
import { claimDots, waterfallOf, type ClaimDot } from '@/lib/story';
import type { Answer } from '@/lib/types';
import { cn } from '@/lib/utils';

const PLOT = 'absolute inset-x-0 bottom-0 top-9';

export function Waterfall({ answer }: { answer: Answer }) {
  const steps = waterfallOf(answer);
  if (!steps.length) return <p className="m-0 text-muted-foreground">No agreement terms, so no price steps.</p>;
  const lows = steps.filter((s) => s.kind === 'total').map((s) => s.to);
  const base = Math.floor((Math.min(...lows) * 0.9) / 100000) * 100000;
  const top = Math.max(...steps.map((s) => Math.max(s.from, s.to)));
  const at = (v: number) => ((Math.max(v, base) - base) / (top - base)) * 100;
  return (
    <figure className="m-0 flex flex-col gap-2">
      <figcaption className="text-sm text-muted-foreground">
        Annual charge in INR, step by step. Bars start at {inr(base)}, not zero, so the small steps stay visible.
      </figcaption>
      <div className="overflow-x-auto">
        <ol className="m-0 flex min-w-[46rem] list-none gap-2 p-0" aria-label="Price steps">
          {steps.map((s) => {
            const lo = Math.min(s.from, s.to);
            const hi = Math.max(s.from, s.to);
            const total = s.kind === 'total';
            return (
              <li key={s.key} className="flex min-w-0 flex-1 flex-col items-stretch" data-step={s.key}>
                <div className="relative h-60">
                  <div className={PLOT}>
                    <span
                      className={cn('absolute inset-x-[18%] rounded-sm', total ? 'bg-primary' : 'border-2 border-primary bg-accent')}
                      style={{ bottom: `${at(total ? base : lo)}%`, height: `max(${at(hi) - at(total ? base : lo)}%, 5px)` }}
                    />
                    <span className="absolute inset-x-0 flex justify-center whitespace-nowrap text-base font-semibold tabular-nums" style={{ bottom: `calc(${at(hi)}% + 4px)` }}>
                      {total ? '' : '+'}
                      {inr(s.value)}
                    </span>
                  </div>
                </div>
                <div className="mt-2 flex flex-col items-center text-center leading-tight">
                  <span className="text-base font-medium">{s.label}</span>
                  {s.note ? <span className="text-sm text-muted-foreground">{s.note}</span> : null}
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </figure>
  );
}

function axisMax(dots: ClaimDot[], real: number | null): number {
  return Math.max(15, Math.ceil(Math.max(real ?? 0, ...dots.map((d) => d.percent)) + 1));
}

function gapText(d: ClaimDot, real: number | null): string {
  if (real === null) return '';
  const size = Math.abs(d.gap);
  if (size < 0.005) return `Matches the real ${percent(real * 100)}`;
  return `${size} ${size === 1 ? 'point' : 'points'} ${d.gap < 0 ? 'below' : 'above'} the real ${percent(real * 100)}`;
}

export function ClaimsAxis({ answer }: { answer: Answer }) {
  const claims = answer.evidence?.claims ?? [];
  const real = typeof answer.price?.bps === 'number' ? answer.price.bps / 100 : claims[0]?.computed_percent ?? null;
  const dots = claimDots(claims, real);
  if (!dots.length) return <p className="m-0 text-muted-foreground">No percentage claims in the visible mail or chat.</p>;
  const max = axisMax(dots, real);
  const x = (v: number) => `${(v / max) * 100}%`;
  const ticks = [0, 5, 10, 15].filter((t) => t <= max);
  if (max > 15) ticks.push(max);
  return (
    <div className="flex flex-col gap-2">
      <p className="m-0 text-sm text-muted-foreground">
        Each dot is a percentage someone claimed. The solid line is the real increase{real !== null ? `, ${percent(real * 100)}` : ''}.
      </p>
      <ul className="m-0 flex list-none flex-wrap gap-x-5 gap-y-1 p-0 text-sm text-muted-foreground" aria-label="Claims key">
        <li className="flex items-center gap-1.5"><span className="inline-block size-3.5 rounded-full bg-primary" aria-hidden="true" />Supplier sender</li>
        <li className="flex items-center gap-1.5"><span className="inline-block size-3 rotate-45 border-2 border-primary" aria-hidden="true" />Other sender</li>
        <li className="flex items-center gap-1.5"><span className="inline-block h-4 w-1 bg-foreground" aria-hidden="true" />Real increase</li>
      </ul>
      <ul className="m-0 flex list-none flex-col gap-0 p-0" aria-label="Claims">
        {dots.map((d) => (
          <li key={d.key} className="grid gap-x-5 gap-y-1 border-t py-3 lg:grid-cols-[11rem_minmax(0,1fr)_minmax(0,22rem)] lg:items-center">
            <span className="flex flex-wrap items-center gap-2">
              <span className="text-xl font-semibold tabular-nums">{d.percent}%</span>
              <Badge tone={d.supplier ? 'accent' : 'neutral'}>{d.supplier ? 'Supplier' : 'Other sender'}</Badge>
            </span>
            <div className="relative h-9" data-claim={d.percent}>
              <span className="absolute inset-x-0 top-1/2 border-t border-dashed" />
              {real !== null ? (
                <>
                  <span className="absolute top-1/2 h-0.5 bg-primary/50" style={{ left: x(Math.min(d.percent, real)), width: `${(Math.abs(d.percent - real) / max) * 100}%` }} />
                  <span className="absolute inset-y-0 w-1 -translate-x-1/2 bg-foreground" style={{ left: x(real) }} aria-hidden="true" />
                </>
              ) : null}
              <span
                className={cn('absolute top-1/2 -translate-x-1/2 -translate-y-1/2', d.supplier ? 'size-5 rounded-full bg-primary' : 'size-4 rotate-45 border-2 border-primary bg-card')}
                style={{ left: x(d.percent) }}
                role="img"
                aria-label={`${d.percent}% ${d.supplier ? 'supplier' : 'other sender'}`}
              />
            </div>
            <div className="flex flex-col gap-1 text-base">
              <span className="font-medium">{gapText(d, real)}</span>
              {d.reasons.map((r) => <span key={r}>Reason: {r}.</span>)}
              <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                <Person id={d.by} />
                {d.ids.map((id) => <RecordButton key={id} id={id} />)}
              </span>
            </div>
          </li>
        ))}
      </ul>
      <div className="relative h-6 lg:ml-[calc(11rem+1.25rem)] lg:mr-[calc(22rem+1.25rem)]" aria-hidden="true">
        {ticks.map((t) => (
          <span key={t} className={cn('absolute whitespace-nowrap text-sm tabular-nums text-muted-foreground', t === max ? '-translate-x-full' : t === 0 ? '' : '-translate-x-1/2')} style={{ left: x(t) }}>{t}%</span>
        ))}
      </div>
    </div>
  );
}

export function PriceSection({ answer }: { answer: Answer }) {
  return (
    <Card aria-labelledby="price-title" className="gap-5 p-5">
      <CardTitle id="price-title" className="text-xl">Price breakdown</CardTitle>
      <Waterfall answer={answer} />
      <div className="flex flex-col gap-2 border-t pt-4">
        <h4 className="m-0 text-lg font-semibold">Claims against the real increase</h4>
        <ClaimsAxis answer={answer} />
      </div>
    </Card>
  );
}
