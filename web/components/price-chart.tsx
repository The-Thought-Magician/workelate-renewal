'use client';

import { Bar, BarChart, Cell, LabelList, ReferenceLine, XAxis, YAxis } from 'recharts';
import { Person } from '@/components/people';
import { RecordButton } from '@/components/record';
import { Card, CardTitle } from '@/components/ui/card';
import { ChartContainer, ChartTooltip, tooltipStyle, type ChartConfig } from '@/components/ui/chart';
import { chargesOf, claimBars, claimRows } from '@/lib/answer';
import { inr, percent } from '@/lib/format';
import type { Answer } from '@/lib/types';

const chargeConfig = { value: { label: 'Annual charge', color: 'var(--chart-1)' } } satisfies ChartConfig;
const claimConfig = {
  supplier: { label: 'Claimed by the supplier in the agreement', color: 'var(--chart-1)' },
  other: { label: 'Claimed by another sender', color: 'var(--chart-3)' },
  real: { label: 'Real increase', color: 'var(--chart-5)' },
} satisfies ChartConfig;

export function PriceChart({ answer }: { answer: Answer }) {
  const charges = chargesOf(answer);
  const claims = claimBars(answer.evidence?.claims ?? []);
  const real = typeof answer.price?.bps === 'number' ? answer.price.bps / 100 : null;
  const top = Math.max(...charges.map((c) => c.value), 1);
  const claimTop = Math.max(...claims.map((c) => c.percent), real ?? 0, 1);
  return (
    <Card aria-labelledby="chart-title">
      <CardTitle id="chart-title">Price chart</CardTitle>
      {charges.length ? (
        <figure className="m-0 flex flex-col gap-2">
          <figcaption className="text-xs text-muted-foreground">Annual charges in INR</figcaption>
          <ChartContainer config={chargeConfig} height={charges.length * 44 + 8} role="img" aria-label={`Annual charges: ${charges.map((c) => `${c.name} ${inr(c.value)}`).join(', ')}`}>
            <BarChart data={charges} layout="vertical" margin={{ left: 0, right: 90, top: 0, bottom: 0 }} accessibilityLayer>
              <XAxis type="number" hide domain={[0, top]} />
              <YAxis type="category" dataKey="name" width={76} tickLine={false} axisLine={false} />
              <ChartTooltip cursor={false} contentStyle={tooltipStyle} formatter={(v) => inr(Number(v))} />
              <Bar dataKey="value" fill="var(--color-value)" radius={4} barSize={22} isAnimationActive={false}>
                <LabelList dataKey="value" position="right" formatter={(v: unknown) => inr(Number(v))} fill="var(--foreground)" style={{ whiteSpace: 'nowrap' }} />
              </Bar>
            </BarChart>
          </ChartContainer>
          <table className="sr-only">
            <caption>Annual charges in INR</caption>
            <tbody>
              {charges.map((c) => (
                <tr key={c.name}>
                  <th scope="row">{c.name}</th>
                  <td>{inr(c.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </figure>
      ) : (
        <p className="text-sm text-muted-foreground">No charges to chart.</p>
      )}

      <figure className="m-0 flex flex-col gap-2 border-t pt-3">
        <figcaption className="text-xs text-muted-foreground">
          Claimed increase against the real increase{real !== null ? ` of ${percent(Math.round(real * 100))}` : ''}
        </figcaption>
        {claims.length && real !== null ? (
          <>
            <ChartContainer
              config={claimConfig}
              height={claims.length * 40 + 24}
              role="img"
              aria-label={`Claimed percentages against the real ${real}%: ${claims.map((c) => `${c.percent}% from ${c.supplier ? 'the supplier' : 'another sender'}`).join(', ')}`}
            >
              <BarChart data={claims} layout="vertical" margin={{ left: 0, right: 40, top: 16, bottom: 0 }} accessibilityLayer>
                <XAxis type="number" hide domain={[0, Math.ceil(claimTop * 1.15)]} />
                <YAxis type="category" dataKey="name" width={116} tickLine={false} axisLine={false} />
                <ChartTooltip cursor={false} contentStyle={tooltipStyle} formatter={(v) => `${v}%`} />
                <ReferenceLine x={real} stroke="var(--color-real)" strokeWidth={2} strokeDasharray="4 3" label={{ value: `Real ${real}%`, position: 'top', fill: 'var(--color-real)', fontSize: 11 }} />
                <Bar dataKey="percent" radius={4} barSize={20} isAnimationActive={false}>
                  {claims.map((c) => (
                    <Cell key={c.name} fill={c.supplier ? 'var(--color-supplier)' : 'var(--color-other)'} />
                  ))}
                  <LabelList
                    dataKey="percent"
                    content={(props) => {
                      const { x, y, height, index } = props;
                      const bar = typeof index === 'number' ? claims[index] : undefined;
                      if (!bar) return null;
                      return (
                        <text x={Number(x) + 8} y={Number(y) + Number(height) / 2} dominantBaseline="central" fontSize={12} fontWeight={600} fill={bar.supplier ? 'var(--primary-foreground)' : 'var(--foreground)'} style={{ whiteSpace: 'nowrap' }}>
                          {bar.percent}%
                        </text>
                      );
                    }}
                  />
                </Bar>
              </BarChart>
            </ChartContainer>
            <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
              {Object.entries(claimConfig).map(([key, c]) => (
                <li key={key} className="flex items-center gap-1.5">
                  <span aria-hidden="true" className="inline-block size-2.5 rounded-sm" style={{ background: c.color }} />
                  {c.label}
                </li>
              ))}
            </ul>
            <ul className="m-0 flex list-none flex-col gap-2 p-0 text-sm" aria-label="Claims">
              {claimRows(answer.evidence?.claims ?? []).map((c) => (
                <li key={c.key} className="flex flex-col gap-1 border-t pt-2">
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="font-semibold tabular-nums">{c.percent}%</span>
                    <span className={c.relation === 'same' ? 'text-good' : 'text-bad'}>
                      {c.relation === 'same' ? 'matches the real rate' : `${Math.abs(c.percent - c.real).toFixed(1)} points ${c.relation} than the real ${c.real}%`}
                    </span>
                  </span>
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                    {c.ids.length > 1 ? `${c.table}s` : c.table}
                    {c.ids.map((id) => <RecordButton key={id} id={id} />)}
                    from {/^x[0-9a-f]{12}$/.test(c.by) ? <Person id={c.by} /> : c.by}
                    {c.supplier ? ' (supplier in the agreement)' : ' (not the supplier in the agreement)'}
                  </span>
                  {c.reasons.map((r) => <span key={r} className="text-xs">Reason: {r}.</span>)}
                </li>
              ))}
            </ul>
            <table className="sr-only">
              <caption>Claimed percentages against the real {real}%</caption>
              <tbody>
                {claims.map((c) => (
                  <tr key={c.name}>
                    <th scope="row">{c.supplier ? 'Supplier' : 'Other sender'}</th>
                    <td>{c.percent}%</td>
                    <td>{c.relation === 'same' ? 'matches the real rate' : `${c.relation} than the real ${real}%`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">No claimed percentages.</p>
        )}
      </figure>
    </Card>
  );
}
