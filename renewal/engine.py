"""Answer questions: group assembly, per-partition caching and the unindexed baseline."""
from __future__ import annotations

import json
import os
import re
import time
from collections import namedtuple

from .index import LEN_BITS, Index
from .load import format_time, load
from .rules import approval, contract, followup, next_action, quote
from .view import View, has_access, scan_store

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, List, Optional, Tuple

    from .index import Key
    from .load import Record
    from .view import Store

    Answer = Dict[str, Any]

CACHE_NAME = re.compile(r'[0-9a-f]{32}\.jsonl')
GROUPS = ['agreement', 'price', 'approval', 'followup', 'next']
RunStats = namedtuple('RunStats', 'recomputed total seconds duplicates conflicts')


def empty() -> Answer:
    return {group: None for group in GROUPS}


def answer(store: Store, question: Record) -> Answer:
    """Five result groups for one question, read through a View at the question clock."""
    task = store.task(question['org'], question['task'])
    if task is None:
        return dict(empty(), q=question['id'])
    v = View(store, question['org'], task['room'], question['viewer'], question['at_s'])
    terms = contract(v, task) if has_access(v) else None
    if terms is None:
        return dict(empty(), q=question['id'])
    price = quote(v, terms)
    approved = approval(v, task, terms, price)
    follow = followup(v, task, terms)
    action = next_action(v, task, follow, approved) if follow else None
    return {
        'q': question['id'],
        'agreement': {'source': terms['source'], 'riders': terms['riders'], 'lot': terms['lot'], 'desk': terms['desk'],
                      'cutoff': format_time(terms['cutoff']), 'original': terms['original'], 'current': terms['current']},
        'price': price,
        'approval': approved,
        'followup': follow and dict(follow, due=format_time(follow['due'])),
        'next': action and dict(action, ring=format_time(action['ring'])),
    }


serialize = json.JSONEncoder(allow_nan=False).encode


def answer_partition(index: Index, key: Key) -> List[str]:
    """Serialized answers of one partition's questions, in file order."""
    store = index.store(key)
    return [serialize(answer(store, q)) for q in index.rows('questions', key)]


def digest_of(index: Index, names: List[str], key: Key) -> str:
    import hashlib
    whole = hashlib.sha256()
    for name in names:
        whole.update(name.encode() + b'\0')
        for chunk in index.chunks(name, key):
            whole.update(chunk)
    return whole.hexdigest()


def partition_digest(index: Index, key: Key, staff: Dict[str, str]) -> str:
    """Hash of the raw bytes every answer of a partition depends on: its kept rows, its questions, its org's staff."""
    if key[0] not in staff:
        staff[key[0]] = digest_of(index, ['staff'], (key[0], None))
    return digest_of(index, [name for name in sorted(index.tables) if name != 'staff'], key) + staff[key[0]]


def cache_path(cache_dir: str, key: Key) -> str:
    import hashlib
    return os.path.join(cache_dir, hashlib.sha256(('%s\0%s' % key).encode()).hexdigest()[:32] + '.jsonl')


def cached_lines(path: str, digest: str, count: int) -> Optional[List[str]]:
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as source:
        lines = source.read().split('\n')
    return lines[1:-1] if lines[0] == digest and len(lines) == count + 2 else None


def partition_lines(index: Index, key: Key, directory: Optional[str], staff: Dict[str, str]) -> Tuple[List[str], bool]:
    """Serialized answers of a partition and whether they were computed now rather than read from its cache file."""
    if directory is None:
        return answer_partition(index, key), True
    path = cache_path(directory, key)
    digest = partition_digest(index, key, staff)
    lines = cached_lines(path, digest, len(index.tables['questions'].parts[key]))
    if lines is not None:
        return lines, False
    lines = answer_partition(index, key)
    with open(path, 'w', encoding='utf-8') as out:
        out.write(digest + '\n' + ''.join(line + '\n' for line in lines))
    return lines, True


def stream(folder: Any, emit: Callable[[str], None], baseline: bool = False, cache_dir: Optional[Any] = None) -> RunStats:
    """Emit one serialized answer per question in question-file order, as soon as every earlier one is ready."""
    started = time.perf_counter()
    if baseline:
        db = load(folder)
        store = scan_store(db)
        for q in db.questions:
            emit(serialize(answer(store, q)))
        return RunStats(len(db.questions), len(db.questions), time.perf_counter() - started, db.duplicates, db.conflicts)
    directory = os.fspath(cache_dir) if cache_dir is not None else None
    if directory is not None:
        os.makedirs(directory, exist_ok=True)
    with Index(folder) as index:
        parts = index.tables['questions'].parts
        order = sorted(p >> LEN_BITS for part in parts.values() for p in part)
        pending: Dict[int, str] = {}
        staff: Dict[str, str] = {}
        following = recomputed = 0
        for key in sorted(parts, key=lambda k: parts[k][0]):
            lines, fresh = partition_lines(index, key, directory, staff)
            recomputed += fresh
            for packed, line in zip(parts[key], lines):
                pending[packed >> LEN_BITS] = line
            while following < len(order) and order[following] in pending:
                emit(pending.pop(order[following]))
                following += 1
        if directory is not None:
            wanted = {cache_path(directory, key) for key in parts}
            for name in os.listdir(directory):
                if CACHE_NAME.fullmatch(name) and os.path.join(directory, name) not in wanted:
                    os.remove(os.path.join(directory, name))
        return RunStats(recomputed, len(parts), time.perf_counter() - started, *index.counts)


def run(folder: Any, baseline: bool = False, cache_dir: Optional[Any] = None) -> Tuple[List[Answer], RunStats]:
    """Every answer as a dict, for callers that want them all at once."""
    lines: List[str] = []
    stats = stream(folder, lines.append, baseline, cache_dir)
    return [json.loads(line) for line in lines], stats
