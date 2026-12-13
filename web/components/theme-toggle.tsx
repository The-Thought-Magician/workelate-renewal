'use client';

import { useEffect, useState } from 'react';
import { useTheme } from 'next-themes';
import { Monitor, Moon, Sun } from 'lucide-react';
import { Button } from '@/components/ui/button';

const ORDER = ['system', 'light', 'dark'] as const;
const ICON = { system: Monitor, light: Sun, dark: Moon } as const;

export function ThemeToggle() {
  const { theme = 'system', setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  const current = mounted && (theme === 'light' || theme === 'dark') ? theme : 'system';
  const following = ORDER[(ORDER.indexOf(current) + 1) % ORDER.length];
  const Icon = ICON[current];
  return (
    <Button variant="ghost" size="icon" onClick={() => setTheme(following)} aria-label={`Theme: ${current}. Switch to ${following}`} title={`Theme: ${current}`}>
      <Icon aria-hidden="true" />
    </Button>
  );
}
