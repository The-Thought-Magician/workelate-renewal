'use client';

import { createContext, useContext, type ReactNode } from 'react';
import { RecordButton } from '@/components/record';

const Names = createContext<Map<string, string>>(new Map());

export function PeopleProvider({ names, children }: { names: Map<string, string>; children: ReactNode }) {
  return <Names.Provider value={names}>{children}</Names.Provider>;
}

/** A person by name, with the staff ID as a record button; the ID alone when the name is unknown. */
export function Person({ id }: { id: string }) {
  const name = useContext(Names).get(id);
  return (
    <span className="inline-flex flex-wrap items-baseline gap-x-1.5">
      {name ? <span className="font-medium">{name}</span> : null}
      <RecordButton id={id} />
    </span>
  );
}
