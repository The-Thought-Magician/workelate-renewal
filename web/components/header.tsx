'use client';

import { LogOut, MessageSquare, PanelsTopLeft, Search } from 'lucide-react';
import { ThemeToggle } from '@/components/theme-toggle';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';

const SIZES = [
  { value: '1000', label: 'Pilot' },
  { value: '10000', label: 'Rollout' },
];

export function Header({ size, onSize, onSearch, chatOpen, onAsk }: { size: string; onSize: (size: string) => void; onSearch: () => void; chatOpen: boolean; onAsk: () => void }) {
  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-2 border-b bg-card px-3 sm:gap-3 sm:px-6">
      <h1 className="m-0 flex items-center gap-2 text-lg font-semibold">
        <PanelsTopLeft className="size-5 text-primary" aria-hidden="true" />
        <span className="hidden sm:inline">Renewal view</span>
      </h1>
      <div role="group" aria-label="Data size" className="ml-1 flex rounded-lg border p-0.5 sm:ml-3">
        {SIZES.map((s) => (
          <button
            key={s.value}
            type="button"
            onClick={() => onSize(s.value)}
            aria-pressed={size === s.value}
            className={cn('rounded-md px-2.5 py-1 text-sm font-medium sm:px-3', size === s.value ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground')}
          >
            {s.label}
          </button>
        ))}
      </div>
      <div className="ml-auto flex items-center gap-1 sm:gap-2">
        <Button variant="outline" size="sm" onClick={onSearch} aria-label="Search tasks" aria-keyshortcuts="Control+K" className="px-2 sm:px-3">
          <Search aria-hidden="true" />
          <span className="hidden sm:inline">Search tasks</span>
          <kbd className="hidden rounded border bg-muted px-1.5 font-mono text-xs text-muted-foreground md:inline">Ctrl K</kbd>
        </Button>
        <ThemeToggle />
        <Button size="sm" onClick={onAsk} aria-label="Ask" aria-expanded={chatOpen} aria-controls="chat-panel" className="px-2 sm:px-3">
          <MessageSquare aria-hidden="true" />
          <span className="hidden sm:inline">Ask</span>
        </Button>
        <form method="post" action="/api/logout">
          <Button type="submit" variant="outline" size="sm" aria-label="Log out" className="px-2 sm:px-3">
            <LogOut aria-hidden="true" />
            <span className="hidden sm:inline">Log out</span>
          </Button>
        </form>
      </div>
    </header>
  );
}
