"""Read the tables once: dedupe by id, parse timestamps to UTC epoch seconds."""
from __future__ import annotations

import json
import os
from collections import namedtuple
from datetime import datetime, timedelta, timezone

TABLES = ['access', 'chat', 'documents', 'handoffs', 'mail', 'policy', 'reminders', 'signoffs', 'staff', 'tasks']
TIME_FIELDS = {'at': 'at_s', 'effective': 'eff_s', 'due': 'due_s', 'access_ends': 'ends_s'}
IST = timezone(timedelta(hours=5, minutes=30))

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, List, Optional, Tuple

    Record = Dict[str, Any]

Db = namedtuple('Db', 'tables questions duplicates conflicts')


def parse_time(text: str) -> int:
    """Epoch seconds of an ISO timestamp; a missing offset means India time."""
    if text.endswith(('Z', 'z')):
        text = text[:-1] + '+00:00'
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=IST)
    return int(moment.timestamp())


def format_time(seconds: Optional[int]) -> Optional[str]:
    """India time to the minute, or None."""
    if seconds is None:
        return None
    return datetime.fromtimestamp(seconds, IST).strftime('%Y-%m-%dT%H:%M+05:30')


def read_lines(folder: Any, name: str) -> List[Record]:
    with open(os.path.join(folder, name + '.jsonl'), encoding='utf-8') as lines:
        return [json.loads(line) for line in lines if line.strip()]


def stamp(record: Record, order: int) -> Record:
    out = dict(record, _n=order)
    for field, parsed in TIME_FIELDS.items():
        out[parsed] = parse_time(record[field]) if record.get(field) else None
    return out


def recorded(row: Record) -> Tuple[float, int]:
    """Recording order: the `at` instant, or file order alone when a row has no `at`."""
    return (float('-inf') if row['at_s'] is None else row['at_s'], row['_n'])


def dedupe(rows: List[Record]) -> Tuple[List[Record], int, int]:
    """One record per (org, id), later-recorded copy wins; counts repeats and differing repeats."""
    kept: Dict[Tuple[Any, Any], Record] = {}
    repeats = differing = 0
    for row in rows:
        key = (row.get('org'), row['id'])
        old = kept.get(key)
        if old is not None:
            repeats += 1
            differing += {k: v for k, v in old.items() if k != '_n'} != {k: v for k, v in row.items() if k != '_n'}
        if old is None or recorded(row) >= recorded(old):
            kept[key] = row
    return sorted(kept.values(), key=lambda r: r['_n']), repeats, differing


def load(folder: Any) -> Db:
    tables: Dict[str, List[Record]] = {}
    duplicates = conflicts = 0
    for name in TABLES:
        unique, repeats, differing = dedupe([stamp(r, i) for i, r in enumerate(read_lines(folder, name))])
        tables[name] = unique
        duplicates += repeats
        conflicts += differing
    questions = [stamp(q, i) for i, q in enumerate(read_lines(folder, 'questions'))]
    return Db(tables, questions, duplicates, conflicts)
