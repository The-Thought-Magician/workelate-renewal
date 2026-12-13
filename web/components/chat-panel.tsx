'use client';

import { X } from 'lucide-react';
import { ChatPane } from '@/components/chat-pane';
import { Button } from '@/components/ui/button';
import type { Question } from '@/lib/types';
import { cn } from '@/lib/utils';

/** The chat as a panel that slides in from the right; it stays mounted while closed so the thread survives. */
export function ChatPanel({ open, onClose, size, task, question, names, reduced }: { open: boolean; onClose: () => void; size: string; task: string; question: Question; names: Map<string, string>; reduced: boolean }) {
  return (
    <aside
      id="chat-panel"
      aria-label="Chat"
      hidden={!open}
      className={cn('fixed bottom-0 right-0 top-14 z-40 flex w-full max-w-[36rem] flex-col border-l bg-card shadow-2xl', open && !reduced && 'anim-sheet')}
    >
      <div className="flex items-center justify-between gap-2 border-b px-4 py-3">
        <h2 className="m-0 text-lg font-semibold">Ask about this stop</h2>
        <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close chat">
          <X aria-hidden="true" />
        </Button>
      </div>
      <ChatPane key={`${size}:${task}`} size={size} question={question} names={names} />
    </aside>
  );
}
