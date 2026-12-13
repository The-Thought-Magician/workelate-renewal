'use client';

import * as React from 'react';
import * as RechartsPrimitive from 'recharts';
import { cn } from '@/lib/utils';

export type ChartConfig = Record<string, { label: string; color: string }>;

const ChartContext = React.createContext<ChartConfig>({});

export function useChartConfig(): ChartConfig {
  return React.useContext(ChartContext);
}

type ChartContainerProps = React.ComponentProps<'div'> & {
  config: ChartConfig;
  height: number;
  children: React.ReactElement;
};

/** Exposes each config colour as --color-KEY and sizes the chart to its parent width. */
function ChartContainer({ config, height, className, children, style, ...props }: ChartContainerProps) {
  const vars = Object.fromEntries(Object.entries(config).map(([key, v]) => [`--color-${key}`, v.color]));
  return (
    <ChartContext.Provider value={config}>
      <div
        className={cn('w-full min-w-0 text-xs [&_.recharts-cartesian-axis-tick_text]:fill-muted-foreground [&_.recharts-text]:fill-foreground', className)}
        style={{ ...vars, ...style, height }}
        {...props}
      >
        <RechartsPrimitive.ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 320, height }}>
          {children}
        </RechartsPrimitive.ResponsiveContainer>
      </div>
    </ChartContext.Provider>
  );
}

const ChartTooltip = RechartsPrimitive.Tooltip;

const tooltipStyle: React.CSSProperties = {
  background: 'var(--card)',
  border: '1px solid var(--border)',
  borderRadius: 8,
  color: 'var(--card-foreground)',
  fontSize: 12,
};

export { ChartContainer, ChartTooltip, tooltipStyle };
