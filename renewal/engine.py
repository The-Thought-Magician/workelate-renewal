"""Answer questions: group assembly, per-partition caching and the unindexed baseline."""
import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from .load import Db, Record, format_time, load
from .rules import approval, contract, followup, next_action, quote
from .view import Store, View, has_access, indexed_store, scan_store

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


def partition_of(store: Store, question: Record) -> Tuple[str, Optional[str]]:
    task = store.task(question['org'], question['task'])
    return question['org'], task['room'] if task else None


def digest(rows: List[Record]) -> str:
    lines = sorted(json.dumps(r, sort_keys=True) for r in rows)
    return hashlib.sha256('\n'.join(lines).encode()).hexdigest()


def partition_hashes(db: Db, keys: List[Tuple[str, Optional[str]]], questions: Dict[Tuple[str, Optional[str]], List[Record]]) -> Dict[Tuple[str, Optional[str]], str]:
    """Content hash of everything a partition's answers can depend on."""
    wanted = set(keys)
    rows: Dict[Tuple[str, Optional[str]], List[Record]] = {k: list(questions[k]) for k in wanted}
    org_staff: Dict[str, List[Record]] = {}
    for name, table in db.tables.items():
        for row in table:
            if name == 'staff':
                org_staff.setdefault(row['org'], []).append(row)
            elif (row['org'], row.get('room')) in wanted:
                rows[(row['org'], row['room'])].append(row)
    staff = {org: digest(r) for org, r in org_staff.items()}
    return {k: digest(rows[k]) + staff.get(k[0], '') for k in wanted}


def run(folder: Path, baseline: bool = False, cache_dir: Optional[Path] = None) -> Tuple[List[Answer], RunStats]:
    started = time.perf_counter()
    db = load(folder)
    if baseline:
        store = scan_store(db)
        answers = [answer(store, q) for q in db.questions]
        return answers, RunStats(len(db.questions), len(db.questions), time.perf_counter() - started, db.duplicates, db.conflicts)
    store = indexed_store(db)
    groups: Dict[Tuple[str, Optional[str]], List[Record]] = {}
    for q in db.questions:
        groups.setdefault(partition_of(store, q), []).append(q)
    cached: Dict[str, Any] = {}
    cache_file = cache_dir / 'answers.json' if cache_dir else None
    if cache_file and cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding='utf-8'))
    hashes = partition_hashes(db, list(groups), groups) if cache_dir else {}
    results: Dict[str, Answer] = {}
    fresh: Dict[str, Any] = {}
    recomputed = 0
    for key, questions in groups.items():
        name = '%s|%s' % key
        entry = cached.get(name)
        if cache_dir and entry and entry['hash'] == hashes[key]:
            part = entry['answers']
        else:
            part = {q['id']: answer(store, q) for q in questions}
            recomputed += 1
        results.update(part)
        fresh[name] = {'hash': hashes.get(key), 'answers': part}
    if cache_dir and cache_file:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(fresh), encoding='utf-8')
    answers = [results[q['id']] for q in db.questions]
    return answers, RunStats(recomputed, len(groups), time.perf_counter() - started, db.duplicates, db.conflicts)
