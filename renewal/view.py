"""The single read path: a View shows only what is visible and in force at its clock."""
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

from .load import Db, Record


class Store(NamedTuple):
    rows: Callable[[str, str, str], List[Record]]
    task: Callable[[str, str], Optional[Record]]
    staff: Callable[[str, str], Optional[Record]]


class View(NamedTuple):
    store: Store
    org: str
    room: str
    viewer: str
    t: int


def indexed_store(db: Db) -> Store:
    """Lookups through (org, room) and id indexes built once."""
    rooms: Dict[Tuple[str, str, str], List[Record]] = {}
    for name, rows in db.tables.items():
        if name in ('staff', 'tasks'):
            continue
        for row in rows:
            rooms.setdefault((name, row['org'], row['room']), []).append(row)
    tasks = {(r['org'], r['id']): r for r in db.tables['tasks']}
    staff = {(r['org'], r['id']): r for r in db.tables['staff']}
    return Store(lambda org, room, table: rooms.get((table, org, room), []),
                 lambda org, task: tasks.get((org, task)),
                 lambda org, who: staff.get((org, who)))


def scan_store(db: Db) -> Store:
    """Same lookups by scanning the full tables every time, with no index."""
    def rows(org: str, room: str, table: str) -> List[Record]:
        return [r for r in db.tables[table] if r['org'] == org and r['room'] == room]

    def one(table: str, org: str, key: str) -> Optional[Record]:
        return next((r for r in db.tables[table] if r['org'] == org and r['id'] == key), None)

    return Store(rows, lambda org, task: one('tasks', org, task), lambda org, who: one('staff', org, who))


def seen(v: View, table: str) -> List[Record]:
    """Records of the view's room recorded at or before the clock."""
    return [r for r in v.store.rows(v.org, v.room, table) if r['at_s'] <= v.t]


def in_force(v: View, row: Record) -> bool:
    return row['eff_s'] is None or row['eff_s'] <= v.t


def latest(rows: List[Record]) -> Optional[Record]:
    """The most recently recorded row; file order breaks a tie."""
    return max(rows, key=lambda r: (r['at_s'], r['_n']), default=None)


def has_access(v: View) -> bool:
    """The viewer's latest access entry is a grant; a revoke wins a tie."""
    mine = [r for r in seen(v, 'access') if r['viewer'] == v.viewer]
    last = max(mine, key=lambda r: (r['at_s'], r['state'] == 'revoke'), default=None)
    return last is not None and last['state'] == 'grant'
