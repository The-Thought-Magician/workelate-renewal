"""Byte-offset index over the table files: exact dedupe, then one (org, room) partition read at a time."""
from __future__ import annotations

import json
import os
import re
from array import array
from collections import namedtuple

from .load import dedupe, recorded, stamp
from .view import Store

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

    from .load import Record

    Key = Tuple[str, Optional[str]]

ROOM_TABLES = ['access', 'chat', 'documents', 'handoffs', 'mail', 'policy', 'reminders', 'signoffs']
SCAN_ORDER = ['tasks'] + ROOM_TABLES + ['staff', 'questions']
LEN_BITS = 24
LEN_MASK = (1 << LEN_BITS) - 1
CHUNK = 1 << 16
OVERLAY = 1 << 39
STR = rb'"([^"\\]*)"'
HEADS = {
    'room': re.compile(rb'\{"id": ?' + STR + rb', ?"org": ?' + STR + rb', ?"room": ?' + STR),
    'staff': re.compile(rb'\{"id": ?' + STR + rb', ?"org": ?' + STR),
    'questions': re.compile(rb'\{"id": ?' + STR + rb', ?"org": ?' + STR + rb', ?"viewer": ?' + STR + rb', ?"task": ?' + STR),
}


class Table:
    """Positions (offset << 24 | length) of lines per partition, copies that lost dedupe, and the kept copy of each id."""

    def __init__(self) -> None:
        self.parts: Dict[Key, 'array[int]'] = {}
        self.dropped: Set[int] = set()
        self.ids: Dict[str, int] = {}
        self.size = 0


Counts = namedtuple('Counts', 'duplicates conflicts')


def ident(org: Any, record_id: Any) -> str:
    return '%s\0%s' % (org, record_id)


def head(name: str, line: bytes) -> Tuple[Any, Any, Any]:
    """Org, id and room (the task for a question) of a line, by its head or else by a full parse."""
    found = HEADS['room' if name in ROOM_TABLES or name == 'tasks' else name].match(line)
    if found:
        values = [g.decode() for g in found.groups()]
        return values[1], values[0], values[-1] if len(values) > 2 else None
    row = json.loads(line)
    if name == 'staff':
        return row['org'], row['id'], None
    if name == 'questions':
        return row['org'], row['id'], row['task']
    return row['org'], row['id'], row.get('room') if name == 'tasks' else row['room']


def read_at(handle: Any, packed: int) -> bytes:
    handle.seek(packed >> LEN_BITS)
    return handle.read(packed & LEN_MASK)


def scan_table(path: str, name: str, rooms: Dict[str, Optional[str]], keep_ids: bool) -> Tuple[Table, Counts]:
    """Index one table file; repeats of an (org, id) are settled by the engine's own dedupe on just those lines."""
    table = Table()
    extra: Dict[str, List[int]] = {}
    first = table.ids
    offset = 0
    with open(path, 'rb') as lines:
        for line in lines:
            if not line.isspace():
                org, rid, third = head(name, line)
                if len(line) > LEN_MASK:
                    raise ValueError('%s: a line is longer than %d bytes' % (path, LEN_MASK))
                packed = offset << LEN_BITS | len(line)
                if name == 'questions':
                    key = (org, rooms.get(ident(org, third)))
                else:
                    key = (org, third)
                    who = ident(org, rid)
                    if who in first:
                        extra.setdefault(who, [first[who]]).append(packed)
                    else:
                        first[who] = packed
                part = table.parts.get(key)
                if part is None:
                    part = table.parts[key] = array('Q')
                part.append(packed)
            offset += len(line)
        table.size = offset
        repeats = differing = 0
        if extra:
            packs = sorted(p for group in extra.values() for p in group)
            rows = [stamp(json.loads(read_at(lines, p)), p >> LEN_BITS) for p in packs]
            unique, repeats, differing = dedupe(rows)
            table.dropped = {r['_n'] for r in rows} - {r['_n'] for r in unique}
            where = {p >> LEN_BITS: p for p in packs}
            for row in unique:
                first[ident(row.get('org'), row['id'])] = where[row['_n']]
    if not keep_ids and name not in ('tasks', 'staff'):
        table.ids = {}
    return table, Counts(repeats, differing)


class Index:
    """All tables indexed by byte offset; rows are parsed only for the partition asked for."""

    def __init__(self, folder: Any, keep_ids: bool = False, overlay: Optional[Any] = None) -> None:
        self.folder = os.fspath(folder)
        self.overlay = os.fspath(overlay) if overlay is not None else None
        self.overlay_handles: Dict[str, Any] = {}
        self.keep_ids = keep_ids
        self.tables: Dict[str, Table] = {}
        self.rooms: Dict[str, Optional[str]] = {}
        self.handles: Dict[str, Any] = {}
        duplicates = conflicts = 0
        for name in SCAN_ORDER:
            self.tables[name], counts = scan_table(self.path(name), name, self.rooms, keep_ids)
            duplicates += counts.duplicates
            conflicts += counts.conflicts
            self.handles[name] = open(self.path(name), 'rb', buffering=0)
            if name == 'tasks':
                self.rooms = self.task_rooms()
        self.counts = Counts(duplicates, conflicts)
        if self.overlay is not None:
            os.makedirs(self.overlay, exist_ok=True)
            for table in self.tables.values():
                table.size = OVERLAY
            self.replay_overlay()

    def __enter__(self) -> 'Index':
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def close(self) -> None:
        for handle in list(self.handles.values()) + list(self.overlay_handles.values()):
            handle.close()

    def path(self, name: str) -> str:
        return os.path.join(self.folder, name + '.jsonl')

    def task_rooms(self) -> Dict[str, Optional[str]]:
        tasks = self.tables['tasks']
        return {who: head('tasks', self.read('tasks', p))[2] for who, p in tasks.ids.items()}

    def chunks(self, name: str, key: Key) -> Iterator[bytes]:
        """The bytes of the kept rows of one partition in file order, neighbouring lines read together."""
        table = self.tables[name]
        start = size = 0
        for packed in table.parts.get(key, ()):
            offset, length = packed >> LEN_BITS, packed & LEN_MASK
            if offset in table.dropped:
                continue
            if size and offset == start + size and size + length <= CHUNK:
                size += length
                continue
            if size:
                yield self.read(name, start << LEN_BITS | size)
            start, size = offset, length
        if size:
            yield self.read(name, start << LEN_BITS | size)

    def rows(self, name: str, key: Key) -> List[Record]:
        table = self.tables[name]
        return [stamp(json.loads(self.read(name, p)), p >> LEN_BITS)
                for p in table.parts.get(key, ()) if p >> LEN_BITS not in table.dropped]

    def row(self, name: str, org: str, record_id: str) -> Optional[Record]:
        packed = self.tables[name].ids.get(ident(org, record_id))
        if packed is None:
            return None
        return stamp(json.loads(self.read(name, packed)), packed >> LEN_BITS)

    def store(self, key: Key) -> Store:
        """A Store holding only this partition's rows; the task and staff rows are read on demand."""
        org, room = key
        held = {(name, org, room): self.rows(name, key) for name in ROOM_TABLES}
        found: Dict[Tuple[str, str, str], Optional[Record]] = {}

        def one(name: str, who_org: str, record_id: str) -> Optional[Record]:
            slot = (name, who_org, record_id)
            if slot not in found:
                found[slot] = self.row(name, who_org, record_id)
            return found[slot]

        return Store(lambda o, r, table: held.get((table, o, r), []),
                     lambda o, task: one('tasks', o, task),
                     lambda o, who: one('staff', o, who))

    def append(self, name: str, record: Record) -> Tuple[Key, List[Key]]:
        """Add one record under the batch dedupe rule: the event's partition and every partition whose rows changed."""
        line = json.dumps(record, separators=(',', ':'), allow_nan=False).encode()
        return self.register(name, line, None)

    def register(self, name: str, line: bytes, offset: Optional[int]) -> Tuple[Key, List[Key]]:
        """Index a line as if appended to the table; it is written to the overlay unless it is already there at offset."""
        row = json.loads(line)
        org, rid, third = head(name, line)
        table = self.tables[name]
        event: Key = (org, self.rooms.get(ident(org, third)) if name == 'questions' else third)
        changed: List[Key] = [event]
        who = ident(org, rid)
        old = table.ids.get(who) if name != 'questions' else None
        wins = True
        if old is not None:
            previous = json.loads(self.read(name, old))
            if previous == row:
                return event, []
            wins = recorded(stamp(row, table.size)) >= recorded(stamp(previous, old >> LEN_BITS))
            if wins:
                changed.append((org, previous.get('room')))
        if offset is None:
            offset = self.write(name, line)
        packed = offset << LEN_BITS | (len(line) + 1)
        table.size = offset + len(line) + 1
        if not wins:
            table.dropped.add(offset)
            return event, []
        if old is not None:
            table.dropped.add(old >> LEN_BITS)
        if name != 'questions' and (name in ('tasks', 'staff') or self.keep_ids):
            table.ids[who] = packed
        part = table.parts.get(event)
        if part is None:
            part = table.parts[event] = array('Q')
        part.append(packed)
        if name == 'tasks' and self.rooms.get(who) != third:
            self.rooms[who] = third
            self.rekey_questions()
            changed.append((org, None))
        return event, changed

    def rekey_questions(self) -> None:
        """Regroup every question by the room its task has now."""
        table = self.tables['questions']
        packs = sorted(p for part in table.parts.values() for p in part)
        table.parts = {}
        for packed in packs:
            org, _, task = head('questions', self.read('questions', packed))
            table.parts.setdefault((org, self.rooms.get(ident(org, task))), array('Q')).append(packed)

    def write(self, name: str, line: bytes) -> int:
        """Append a line to the overlay file of a table; returns its offset."""
        if self.overlay is None:
            raise ValueError('no overlay folder: the input folder is never written')
        with open(self.overlay_path(name), 'ab') as out:
            out.write(line + b'\n')
        return self.tables[name].size

    def replay_overlay(self) -> None:
        """Index the events an earlier state left in the overlay, dropping a torn last line."""
        for name in SCAN_ORDER:
            path = self.overlay_path(name)
            if not os.path.exists(path):
                continue
            good = OVERLAY
            with open(path, 'rb') as lines:
                for line in lines:
                    if not line.endswith(b'\n'):
                        break
                    self.register(name, line[:-1], good)
                    good += len(line)
            os.truncate(path, good - OVERLAY)

    def overlay_path(self, name: str) -> str:
        return os.path.join(self.overlay, name + '.jsonl')

    def read(self, name: str, packed: int) -> bytes:
        """The bytes of a position, from the input file or from the overlay file."""
        offset = packed >> LEN_BITS
        if offset < OVERLAY:
            return read_at(self.handles[name], packed)
        if name not in self.overlay_handles:
            self.overlay_handles[name] = open(self.overlay_path(name), 'rb', buffering=0)
        return read_at(self.overlay_handles[name], (offset - OVERLAY) << LEN_BITS | packed & LEN_MASK)
