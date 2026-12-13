'use client';

import { ArrowRight, ChevronDown, CircleCheck, CircleHelp, CircleX, Info, TriangleAlert } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Card, CardTitle } from '@/components/ui/card';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import { PriceSection } from '@/components/price-section';
import { Person } from '@/components/people';
import { RecordButton } from '@/components/record';
import { GROUP_LABEL, LEGEND, cardsOf, chipsOf, diffRows, hasAccess, rejectedGroups, tableWord, verdictOf, type Chip, type Line, type Shown } from '@/lib/answer';
import { GROUPS, type Answer, type Draft, type Group, type Rejected } from '@/lib/types';
import { cn } from '@/lib/utils';

const TONE_ICON = { good: CircleCheck, bad: CircleX, warn: TriangleAlert, neutral: CircleHelp } as const;

export function Chips({ chips }: { chips: Chip[] }) {
  return (
    <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0" aria-label="Status">
      {chips.map((c) => {
        const Icon = TONE_ICON[c.tone];
        return (
          <li key={c.key}>
            <Badge tone={c.tone} className="px-3 py-1 text-base [&_svg]:size-4">
              <Icon aria-hidden="true" />
              {c.label}
            </Badge>
          </li>
        );
      })}
    </ul>
  );
}

function Verdict({ answer }: { answer: Answer }) {
  const v = verdictOf(answer);
  const Icon = TONE_ICON[v.tone];
  return (
    <div
      role="status"
      aria-label="Verdict"
      className={cn(
        'flex items-start gap-4 rounded-xl border border-l-8 bg-card p-5 lg:p-6',
        v.tone === 'good' ? 'border-l-good' : v.tone === 'bad' ? 'border-l-bad' : 'border-l-warn',
      )}
    >
      <Icon className={cn('mt-1 size-8 shrink-0', v.tone === 'good' ? 'text-good' : v.tone === 'bad' ? 'text-bad' : 'text-warn')} aria-hidden="true" />
      <p className="m-0 text-[1.65rem] font-normal leading-snug sm:text-[1.8rem]">
        <strong>{v.head}</strong> <LineView inline line={v.rest} />
      </p>
    </div>
  );
}

function AgentCard({ agent }: { agent: NonNullable<Answer['agent']> }) {
  return (
    <Card aria-labelledby="card-agent" className="gap-2 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <CardTitle id="card-agent" className="text-base">Agent reply</CardTitle>
        <Chips
          chips={[
            agent.called ? { key: 'called', tone: 'good', label: 'Called the answer tool' } : { key: 'called', tone: 'warn', label: 'Did not call the tool' },
            agent.blocked ? { key: 'guard', tone: 'warn', label: 'Guard blocked it: plain facts shown' } : { key: 'guard', tone: 'good', label: 'Guard passed' },
          ]}
        />
      </div>
      <p className="m-0 whitespace-pre-wrap text-sm leading-relaxed">{agent.shown}</p>
      <p className="m-0 text-xs text-muted-foreground">From the Gemini agent run (run.py --agent). The model only words the facts. The answer above comes from the tool.</p>
    </Card>
  );
}

function Legend() {
  return (
    <Collapsible className="rounded-md border bg-card text-sm">
      <CollapsibleTrigger className="group flex w-full items-center gap-2 rounded-md px-3 py-2 text-left font-medium">
        <Info className="size-4 text-muted-foreground" aria-hidden="true" />
        Legend
        <ChevronDown className="ml-auto size-4 transition-transform group-data-[state=open]:rotate-180" aria-hidden="true" />
      </CollapsibleTrigger>
      <CollapsibleContent>
        <dl className="m-0 grid grid-cols-1 gap-x-4 gap-y-1 border-t px-3 py-2 sm:grid-cols-[max-content_1fr]">
          {LEGEND.map((l) => (
            <div key={l.label} className="contents">
              <dt className="font-medium">{l.label}</dt>
              <dd className="m-0 mb-1 text-muted-foreground sm:mb-0">{l.meaning}</dd>
            </div>
          ))}
        </dl>
      </CollapsibleContent>
    </Collapsible>
  );
}

function LineView({ line, inline }: { line: Line; inline?: boolean }) {
  const Wrap = inline ? 'span' : 'p';
  return (
    <Wrap className="m-0">
      {line.map((seg, i) =>
        typeof seg === 'string' ? <span key={i}>{seg}</span> : 'person' in seg ? <Person key={i} id={seg.person} /> : <RecordButton key={i} id={seg.id} className="mx-0.5 align-baseline" />,
      )}
    </Wrap>
  );
}


function ShownView({ value }: { value: Shown }) {
  if ('person' in value) return <Person id={value.person} />;
  if ('ids' in value) return <span className="flex flex-wrap gap-1">{value.ids.map((id) => <RecordButton key={id} id={id} />)}</span>;
  return <span>{value.text}</span>;
}

export function ChangeDiff({ now, before, names, beforeLabel }: { now: Answer; before: Answer | null; names: Map<string, string>; beforeLabel: string }) {
  if (!before) return <p className="text-sm text-muted-foreground">This is the first clock stop of the task, so there is nothing to compare.</p>;
  if (!hasAccess(before)) return <p className="text-sm text-muted-foreground">The earlier stop ({beforeLabel}) showed nothing to this viewer, so there is nothing to compare.</p>;
  const rows = diffRows(before, now, names);
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-muted-foreground">Compared with the stop at {beforeLabel}.</p>
      {rows.length ? (
        <ul className="m-0 flex list-none flex-col gap-2 p-0" aria-label="Changes">
          {rows.map((r) => (
            <li key={r.key} className="grid gap-1 rounded-md border p-2 text-sm sm:grid-cols-[10rem_minmax(0,1fr)] sm:items-center">
              <span className="font-medium">
                <span className="text-xs font-normal text-muted-foreground">{GROUP_LABEL[r.group]}</span>
                <br />
                {r.label}
              </span>
              <span className="flex min-w-0 flex-wrap items-center gap-2">
                <span className="rounded bg-diff-from px-2 py-0.5 line-through decoration-bad/60" aria-label="Before">
                  <ShownView value={r.from} />
                </span>
                <ArrowRight className="size-4 shrink-0 text-muted-foreground" aria-label="changed to" role="img" />
                <span className="rounded bg-diff-to px-2 py-0.5 font-medium" aria-label="After">
                  <ShownView value={r.to} />
                </span>
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm">Nothing changed.</p>
      )}
    </div>
  );
}

function DraftCard({ title, draft }: { title: string; draft: Draft | null }) {
  return (
    <Card>
      <CardTitle>{title}</CardTitle>
      {draft ? (
        <>
          <p className="m-0 text-xs text-muted-foreground">
            To {draft.to}. Subject: {draft.subject}
            {draft.leak_check ? (draft.leak_check.clean ? '. Leak check: clean.' : `. Leak check found: ${draft.leak_check.found.join(', ')}.`) : ''}
          </p>
          <pre className="m-0 whitespace-pre-wrap font-mono text-xs leading-5">{draft.text}</pre>
        </>
      ) : (
        <p className="m-0 text-sm text-muted-foreground">No draft for this stop.</p>
      )}
    </Card>
  );
}

function RejectedRow({ item, group, reason }: { item: Rejected; group: Group; reason?: string }) {
  const sentByUs = group === 'price' && item.table === 'mail' && item.summary?.startsWith('Sent');
  return (
    <div className="flex flex-col gap-1">
      {reason ? <span>{reason}</span> : null}
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <RecordButton id={item.id} />
        <span className="text-xs text-muted-foreground">{item.summary ?? tableWord(item.table)}</span>
      </span>
      {sentByUs ? <span className="text-xs text-muted-foreground">Sent by us, not a supplier quote mail.</span> : null}
    </div>
  );
}

function Section({ title, count, badge, tone, children, defaultOpen }: { tone?: 'bad'; title: string; count?: number; badge?: React.ReactNode; children: React.ReactNode; defaultOpen?: boolean }) {
  return (
    <Collapsible defaultOpen={defaultOpen} className={cn('rounded-lg border bg-card', tone === 'bad' && 'border-bad/40')}>
      <CollapsibleTrigger className="group flex w-full items-center gap-2 rounded-lg px-4 py-3 text-left text-sm font-semibold">
        <span className={cn(tone === 'bad' && 'text-bad')}>{title}</span>
        {count !== undefined ? <Badge tone={tone}>{count}</Badge> : null}
        {badge}
        <ChevronDown className="ml-auto size-4 transition-transform group-data-[state=open]:rotate-180" aria-hidden="true" />
      </CollapsibleTrigger>
      <CollapsibleContent className="border-t p-4">{children}</CollapsibleContent>
    </Collapsible>
  );
}

export function NoAccess() {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed p-10 text-center" role="status">
      <CircleHelp className="size-8 text-muted-foreground" aria-hidden="true" />
      <p className="m-0 text-base font-medium">No access: nothing is shown</p>
    </div>
  );
}

export function AnswerView({ answer, names, before, beforeLabel }: { answer: Answer; names: Map<string, string>; before: Answer | null; beforeLabel: string }) {
  if (!hasAccess(answer)) return <NoAccess />;
  const support = answer.evidence?.support ?? {};
  const rejected = answer.evidence?.rejected ?? {};
  const rejectedTotal = GROUPS.reduce((n, g) => n + (rejected[g]?.length ?? 0), 0);
  return (
    <div className="flex flex-col gap-5">
      <Verdict answer={answer} />
      {answer.agent ? <AgentCard agent={answer.agent} /> : null}
      <div className="flex flex-col gap-2">
        <Chips chips={chipsOf(answer)} />
        <Legend />
      </div>
      <div className="columns-1 gap-4 lg:columns-2">
        {cardsOf(answer).map((card) => (
          <Card key={card.key} aria-labelledby={`card-${card.key}`} className="mb-4 break-inside-avoid">
            <div>
              <CardTitle id={`card-${card.key}`} className="text-lg">{card.title}</CardTitle>
              <p className="m-0 mt-1 text-sm text-muted-foreground">{card.question}</p>
            </div>
            <div className={cn('flex flex-col gap-1.5 text-base', card.muted && 'text-muted-foreground')}>
              {card.lines.map((line, i) => <LineView key={i} line={line} />)}
            </div>
          </Card>
        ))}
      </div>
      <PriceSection answer={answer} />
      <Section title="Evidence" count={GROUPS.reduce((n, g) => n + (support[g]?.length ?? 0), 0)}>
        <dl className="m-0 grid grid-cols-1 gap-x-4 gap-y-2 sm:grid-cols-[max-content_minmax(0,1fr)]">
          {GROUPS.filter((g) => support[g]?.length).map((g) => (
            <div key={g} className="contents">
              <dt className="font-medium">{GROUP_LABEL[g]}</dt>
              <dd className="m-0 mb-2 flex flex-wrap gap-1 sm:mb-0">{support[g].map((id) => <RecordButton key={id} id={id} />)}</dd>
            </div>
          ))}
        </dl>
      </Section>
      <Section title="All changes since the earlier stop">
        <ChangeDiff now={answer} before={before} names={names} beforeLabel={beforeLabel} />
      </Section>
      <Section title="Rejected records" count={rejectedTotal} tone={rejectedTotal ? 'bad' : undefined}>
        <div className="flex flex-col gap-3">
          {rejectedTotal === 0 ? <p className="m-0 text-sm text-muted-foreground">Nothing was turned down.</p> : null}
          {GROUPS.filter((g) => rejected[g]?.length).map((g) => (
            <div key={g}>
              <h4 className="m-0 mb-1 text-sm font-medium text-bad">
                {GROUP_LABEL[g]} ({rejected[g].length})
              </h4>
              <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm">
                {rejectedGroups(rejected[g]).map((grp) => (
                  <li key={grp.key} className="border-l-2 border-t border-l-bad pl-2 pt-1">
                    {grp.items.length === 1 ? (
                      <RejectedRow item={grp.items[0]} group={g} reason={`${grp.label}`} />
                    ) : (
                      <Collapsible>
                        <CollapsibleTrigger className="group flex w-full items-start gap-2 rounded text-left font-medium">
                          <ChevronDown className="mt-0.5 size-4 shrink-0 transition-transform group-data-[state=open]:rotate-180" aria-hidden="true" />
                          {grp.label}
                        </CollapsibleTrigger>
                        <CollapsibleContent>
                          <ul className="m-0 mt-1 flex list-none flex-col gap-1 p-0 pl-6">
                            {grp.items.map((r) => (
                              <li key={r.id}>
                                <RejectedRow item={r} group={g} />
                              </li>
                            ))}
                          </ul>
                        </CollapsibleContent>
                      </Collapsible>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Section>
      <Section title="Drafts" badge={<Badge tone="warn">Simulation, never sent</Badge>}>
        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            <DraftCard title="Internal reminder" draft={answer.drafts?.reminder ?? null} />
            <DraftCard title="Supplier HOLD request" draft={answer.drafts?.supplier_hold ?? null} />
          </div>
          {answer.drafts?.note ? <p className="m-0 text-sm text-muted-foreground">{answer.drafts.note}</p> : null}
        </div>
      </Section>
    </div>
  );
}
