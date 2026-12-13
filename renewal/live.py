"""State for a long-lived server: input offsets, an event overlay and a capped cache of answered partitions."""
from __future__ import annotations

import json
from collections import OrderedDict

from .engine import answer_partition
from .index import ROOM_TABLES, Index

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, List

    from .engine import Answer
    from .index import Key
    from .load import Record

EVENT_TABLES = frozenset(ROOM_TABLES + ['staff', 'tasks', 'questions'])


class State:
    """Offset index of the folder and an LRU of serialized answers per (org, room)."""

    def __init__(self, folder: Any, overlay: Any, capacity: int = 64) -> None:
        self.index = Index(folder, keep_ids=True, overlay=overlay)
        self.capacity = capacity
        self.cache: 'OrderedDict[Key, List[str]]' = OrderedDict()

    def close(self) -> None:
        self.index.close()


def open_state(folder: Any, overlay: Any, capacity: int = 64) -> State:
    """Open a folder read-only; new events are appended under overlay, a writable folder of the caller's choice."""
    return State(folder, overlay, capacity)


def answers_of(state: State, key: Key) -> List[Answer]:
    """Answers of one partition's questions in file order, from the cache or computed now."""
    lines = state.cache.get(key)
    if lines is None:
        lines = state.cache[key] = answer_partition(state.index, key)
        if len(state.cache) > state.capacity:
            state.cache.popitem(last=False)
    else:
        state.cache.move_to_end(key)
    return [json.loads(line) for line in lines]


def apply_event(state: State, table: str, record: Record) -> List[Answer]:
    """Apply one record under the batch dedupe rule and re-answer the questions of its (org, room)."""
    if table not in EVENT_TABLES:
        raise ValueError('unknown table: ' + table)
    event, changed = state.index.append(table, record)
    for key in changed:
        state.cache.pop(key, None)
    if table == 'staff':
        stale = [key for key in state.cache if key[0] == event[0]]
        for key in stale:
            del state.cache[key]
        keys: List[Key] = [key for key in state.index.tables['questions'].parts if key[0] == event[0]]
        return [row for key in keys for row in answers_of(state, key)]
    return answers_of(state, event)
