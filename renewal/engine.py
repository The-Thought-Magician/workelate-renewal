"""Answer questions: group assembly, per-partition caching and the unindexed baseline."""
import json
import os
import time
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

from .index import SHIFT, Index, Key
from .load import Record, format_time, load
from .rules import approval, contract, followup, next_action, quote
from .view import Store, View, has_access, scan_store

GROUPS = ['agreement', 'price', 'approval', 'followup', 'next']
Answer = Dict[str, Any]


class RunStats(NamedTuple):
    recomputed: int
    total: int
    seconds: float
    duplicates: int
    conflicts: int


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


def serialize(result: Answer) -> str:
    return json.dumps(result, allow_nan=False)


def answer_partition(index: Index, key: Key) -> List[str]:
    """Serialized answers of one partition's questions, in file order."""
    store = index.store(key)
    return [serialize(answer(store, q)) for q in index.rows('questions', key)]


def partition_digest(index: Index, key: Key, staff: Dict[str, str]) -> str:
    """Hash of the raw lines every answer of a partition depends on: its kept rows, its questions, its org's staff."""
    import hashlib
    whole = hashlib.sha256()
    for name in sorted(index.tables):
        if name != 'staff':
            whole.update(name.encode() + b'\0')
            for line in index.lines(name, key):
                whole.update(line)
    if key[0] not in staff:
        staff[key[0]] = hashlib.sha256(b''.join(index.lines('staff', (key[0], None)))).hexdigest()
    return whole.hexdigest() + staff[key[0]]


def cache_path(cache_dir: str, key: Key) -> str:
    import hashlib
    return os.path.join(cache_dir, hashlib.sha256(('%s\0%s' % key).encode()).hexdigest()[:32] + '.jsonl')


def cached_lines(path: str, digest: str, count: int) -> Optional[List[str]]:
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as source:
        lines = source.read().split('\n')
    return lines[1:-1] if lines[0] == digest and len(lines) == count + 2 else None


def stream(folder: Any, emit: Callable[[str], None], baseline: bool = False, cache_dir: Optional[Any] = None) -> RunStats:
    """Emit one serialized answer per question in question-file order, as soon as every earlier one is ready."""
    started = time.perf_counter()
    if baseline:
        db = load(folder)
        store = scan_store(db)
        for q in db.questions:
            emit(serialize(answer(store, q)))
        return RunStats(len(db.questions), len(db.questions), time.perf_counter() - started, db.duplicates, db.conflicts)
    with Index(folder) as index:
        parts = index.tables['questions'].parts
        pending: Dict[int, str] = {}
        staff: Dict[str, str] = {}
        following = recomputed = 0
        directory = os.fspath(cache_dir) if cache_dir is not None else None
        if directory is not None:
            os.makedirs(directory, exist_ok=True)
        kept = set()
        for key in sorted(parts, key=lambda k: parts[k][0]):
            lines = None
            if directory is not None:
                path = cache_path(directory, key)
                kept.add(os.path.basename(path))
                digest = partition_digest(index, key, staff)
                lines = cached_lines(path, digest, len(parts[key]))
            if lines is None:
                lines = answer_partition(index, key)
                recomputed += 1
                if directory is not None:
                    with open(path, 'w', encoding='utf-8') as out:
                        out.write(digest + '\n' + ''.join(line + '\n' for line in lines))
            for packed, line in zip(parts[key], lines):
                pending[packed >> SHIFT] = line
            while following in pending:
                emit(pending.pop(following))
                following += 1
        if directory is not None:
            for stale in set(os.listdir(directory)) - kept:
                if stale.endswith('.jsonl'):
                    os.remove(os.path.join(directory, stale))
        return RunStats(recomputed, len(parts), time.perf_counter() - started, *index.counts)


def run(folder: Any, baseline: bool = False, cache_dir: Optional[Any] = None) -> Tuple[List[Answer], RunStats]:
    """Every answer as a dict, for callers that want them all at once."""
    lines: List[str] = []
    stats = stream(folder, lines.append, baseline, cache_dir)
    return [json.loads(line) for line in lines], stats
