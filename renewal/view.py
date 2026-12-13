"""The single read path: a View shows only what is visible and in force at its clock."""
from __future__ import annotations

from collections import namedtuple

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Dict, List, Optional, Tuple

    from .load import Db, Record

Store = namedtuple('Store', 'rows task staff')
View = namedtuple('View', 'store org room viewer t')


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
