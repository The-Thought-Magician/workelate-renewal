"""Eight read-only tools over a live state for one (org, viewer, task, clock)."""
from __future__ import annotations

from .engine import answer
from .index import ROOM_TABLES
from .load import format_time, parse_time
from .view import View, has_access, seen

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, List, Optional, Tuple

    from .live import State

    Result = Dict[str, Any]

REFUSED: 'Result' = {'ok': False, 'refused': 'no access'}
NOT_VISIBLE: 'Result' = {'ok': False, 'visible': False}
TIMELINE_CAP = 200
TEXT_CAP = 6000
DRAFTS_NOTE = 'drafts are not wired yet'
KIND_FIELD = {'documents': 'kind', 'mail': 'delivery', 'signoffs': 'decision', 'access': 'state', 'handoffs': 'status',
              'reminders': 'status'}


class Ctx:
    """One View of one task, built once and shared by the tools of a turn."""

    def __init__(self, state: State, org: str, viewer: str, task: str, at: str) -> None:
        self.state, self.org, self.viewer, self.task_id, self.at = state, org, viewer, task, at
        self.t = parse_time(at)
        self.task = state.index.row('tasks', org, task)
        self.view: Optional[View] = None
        self.allowed = False
        if self.task is not None:
            store = state.index.store((org, self.task['room']))
            self.view = View(store, org, self.task['room'], viewer, self.t)
            self.allowed = has_access(self.view)
        self._groups: Optional[Result] = None

    def groups(self) -> Result:
        if self._groups is None:
            row = {'id': 'tool', 'org': self.org, 'viewer': self.viewer, 'task': self.task_id, 'at_s': self.t}
            out = answer(self.view.store, row)  # type: ignore[union-attr]
            out.pop('q')
            self._groups = out
        return self._groups


def group_tool(name: str) -> Callable[[Ctx], Result]:
    def tool(ctx: Ctx) -> Result:
        if not ctx.allowed:
            return dict(REFUSED)
        return {'ok': True, name: ctx.groups()[name]}
    tool.__name__ = name
    return tool


def who_can_see(ctx: Ctx) -> Result:
    """Viewers whose latest access entry in the task's room is a grant."""
    if not ctx.allowed:
        return dict(REFUSED)
    v = ctx.view
    entries: Dict[str, List[Any]] = {}
    for r in seen(v, 'access'):
        entries.setdefault(r['viewer'], []).append(r)
    granted = []
    for who, rows in entries.items():
        last = max(rows, key=lambda r: (r['at_s'], r['state'] == 'revoke'))
        if last['state'] == 'grant':
            granted.append({'viewer': who, 'access': last['id']})
    granted.sort(key=lambda g: g['viewer'])
    return {'ok': True, 'task': ctx.task_id, 'room': v.room, 'viewers': granted}


def agreement(ctx: Ctx) -> Result:
    return group_tool('agreement')(ctx)


def price(ctx: Ctx) -> Result:
    return group_tool('price')(ctx)


def approval(ctx: Ctx) -> Result:
    return group_tool('approval')(ctx)


def followup(ctx: Ctx) -> Result:
    return group_tool('followup')(ctx)


def next_action(ctx: Ctx) -> Result:
    """The next group plus a placeholder until renewal.drafts is wired (reminder and supplier_hold drafts)."""
    out = group_tool('next')(ctx)
    if out['ok']:
        out['drafts'] = {'note': DRAFTS_NOTE}
    return out


def public(row: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: v for k, v in row.items() if not k.startswith('_') and not k.endswith('_s')}
    if isinstance(out.get('text'), str):
        out['text'] = out['text'][:TEXT_CAP]
    if isinstance(out.get('body'), str):
        out['body'] = out['body'][:TEXT_CAP]
    return out


def evidence(ctx: Ctx, record_id: str) -> Result:
    """One record of the View's room, recorded at or before the clock; anything else is not visible, with no details."""
    if not ctx.allowed:
        return dict(REFUSED)
    for table in ROOM_TABLES:
        for row in seen(ctx.view, table):
            if row['id'] == record_id:
                return {'ok': True, 'visible': True, 'table': table, 'record': public(row)}
    return dict(NOT_VISIBLE)


def timeline(ctx: Ctx) -> Result:
    """Headers of visible records in time order: id, table, time, short kind."""
    if not ctx.allowed:
        return dict(REFUSED)
    rows: List[Tuple[int, int, str, Dict[str, Any]]] = []
    for table in ROOM_TABLES:
        for r in seen(ctx.view, table):
            rows.append((r['at_s'], r['_n'], table, r))
    rows.sort(key=lambda x: (x[0], x[2], x[1]))
    items = [{'id': r['id'], 'table': table, 'time': format_time(r['at_s']), 'kind': str(r.get(KIND_FIELD.get(table, ''), table))[:20]}
             for _, _, table, r in rows[-TIMELINE_CAP:]]
    return {'ok': True, 'count': len(rows), 'records': items}


TOOLS: Dict[str, Callable[..., Result]] = {
    'who_can_see': who_can_see, 'agreement': agreement, 'price': price, 'approval': approval,
    'followup': followup, 'next_action': next_action, 'evidence': evidence, 'timeline': timeline,
}
DOCS = {
    'who_can_see': 'Viewers who currently have access to the task room.',
    'agreement': 'Signed agreement terms: lot, desk, cut-off, riders, original and current annual charge.',
    'price': 'Best eligible supplier quote and its increase against the current charge.',
    'approval': 'Policy, VP and finance sign-offs, limit check, pause instruction.',
    'followup': 'Task owner, handoff, promise time, reservation state and receipt.',
    'next_action': 'The next action, the reminder proposal and the draft note.',
    'evidence': 'One visible record by ID, or a not-visible result.',
    'timeline': 'Headers of every visible record in time order.',
}


def call(ctx: Ctx, name: str, record_id: Optional[str] = None) -> Result:
    """Run a tool by name; evidence needs a record ID."""
    if name == 'evidence':
        return evidence(ctx, str(record_id or ''))
    return TOOLS[name](ctx)


def run_all(ctx: Ctx, record_ids: List[str]) -> Dict[str, Result]:
    """The results a chat turn passes to the model: every tool once, evidence for each asked record."""
    out = {name: call(ctx, name) for name in TOOLS if name != 'evidence'}
    for rid in record_ids:
        out['evidence:' + rid] = evidence(ctx, rid)
    return out

