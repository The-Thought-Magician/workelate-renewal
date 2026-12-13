"""Eight read-only tools over a live state for one (org, viewer, task, clock)."""
from __future__ import annotations

from .engine import GROUPS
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
        self._explained: Optional[Result] = None
        self._drafts: Optional[Result] = None

    def live_view(self) -> View:
        if self.view is None:
            raise LookupError('no view: the task is not visible to this viewer')
        return self.view

    def explained(self) -> Result:
        """The five groups with support, rejected and claims, computed once through the View."""
        if self._explained is None:
            from .evidence import explain
            row = {'id': 'tool', 'org': self.org, 'viewer': self.viewer, 'task': self.task_id, 'at_s': self.t}
            out = explain(self.live_view().store, row)
            out.pop('q')
            self._explained = out
        return self._explained

    def groups(self) -> Result:
        out = self.explained()
        return {g: out[g] for g in GROUPS}

    def drafts(self) -> Result:
        if self._drafts is None:
            self._drafts = drafts_of(self)
        return self._drafts

    def evidence(self) -> Result:
        out = self.explained()
        return {'support': out['support'], 'rejected': out['rejected'], 'claims': out['claims']}


def draft_view(draft: Any) -> Result:
    from .drafts import leaks, render
    text = render(draft)
    found = leaks(text)
    return {'kind': draft.kind, 'to': draft.to, 'subject': draft.subject, 'text': text, 'leak_check': {'clean': not found, 'found': found}}


def drafts_of(ctx: Ctx) -> Result:
    """Template drafts for the action; a supplier draft that fails the leak check is withheld with a note."""
    from .drafts import reminder, supplier_hold
    from .load import format_time
    out = ctx.explained()
    action, follow, terms = out['next'], out['followup'], out['agreement']
    drafts: Result = {'reminder': None, 'supplier_hold': None, 'note': None}
    if action is None:
        drafts['note'] = 'No draft: the agreement text is incomplete.'
        return drafts
    person = ctx.live_view().store.staff(ctx.org, follow['owner'])
    owner = (person or {}).get('name', follow['owner'])
    if action['reminder'] in ('create', 'replace', 'keep'):
        drafts['reminder'] = draft_view(reminder(owner, action['ring'], follow['due'], ctx.task_id, action['reminder'], format_time(ctx.t)))
    if action['action'] == 'request_hold':
        hold = draft_view(supplier_hold(terms['lot'], terms['desk'], owner))
        if hold['leak_check']['clean']:
            drafts['supplier_hold'] = hold
        else:
            drafts['note'] = 'The supplier draft was withheld: it failed the leak check (%s).' % ', '.join(hold['leak_check']['found'])
    if drafts['reminder'] is None and drafts['supplier_hold'] is None and drafts['note'] is None:
        drafts['note'] = 'No draft is needed for this action.'
    return drafts


def group_tool(name: str) -> Callable[[Ctx], Result]:
    def tool(ctx: Ctx) -> Result:
        if not ctx.allowed:
            return dict(REFUSED)
        out = ctx.explained()
        return {'ok': True, name: out[name], 'support': out['support'][name], 'rejected': out['rejected'][name]}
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
    for g in granted:
        g['name'] = name_of(ctx, g['viewer'])
    return {'ok': True, 'task': ctx.task_id, 'room': v.room, 'viewers': granted}


def name_of(ctx: Ctx, who: Optional[str]) -> Optional[str]:
    row = ctx.live_view().store.staff(ctx.org, who) if who else None
    return row['name'] if row else None


def record_of(ctx: Ctx, table: str, record_id: Optional[str]) -> Optional[Dict[str, Any]]:
    return next((r for r in seen(ctx.live_view(), table) if r['id'] == record_id), None)


def staff_names(ctx: Ctx) -> Result:
    """Every staff name of the org, for the guard to reject a name no fact line gives."""
    rows = ctx.state.index.rows('staff', (ctx.org, None))
    return {'ok': True, 'names': sorted({r['name'] for r in rows if r.get('name')})}


def agreement(ctx: Ctx) -> Result:
    return group_tool('agreement')(ctx)


def price(ctx: Ctx) -> Result:
    out = group_tool('price')(ctx)
    if out['ok']:
        out['claims'] = ctx.explained()['claims']
    return out


def approval(ctx: Ctx) -> Result:
    """The approval group plus the policy limits and each officer's sign-off with the signer's name."""
    out = group_tool('approval')(ctx)
    if out['ok'] and out['approval']['policy']:
        found = out['approval']
        policy = record_of(ctx, 'policy', found['policy'])
        out['limits'] = {'max_bps': policy['max_bps'], 'year_one_limit': policy['year_one_limit']}
        votes = {}
        for key in ('vp', 'finance'):
            vote = record_of(ctx, 'signoffs', found[key])
            votes[key] = vote and {'id': vote['id'], 'by': vote['by'], 'name': name_of(ctx, vote['by']), 'decision': vote['decision']}
        out['votes'] = votes
    return out


def followup(ctx: Ctx) -> Result:
    """The follow-up group plus the owner's name and the time the receipt reached the desk."""
    out = group_tool('followup')(ctx)
    if out['ok'] and out['followup']:
        found = out['followup']
        out['names'] = {found['owner']: name_of(ctx, found['owner'])}
        mail = record_of(ctx, 'mail', found['receipt'])
        out['receipt_at'] = mail and format_time(mail['at_s'])
    return out


def next_action(ctx: Ctx) -> Result:
    """The next group plus the reminder and supplier hold drafts."""
    out = group_tool('next')(ctx)
    if out['ok']:
        out['drafts'] = ctx.drafts()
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
    'price': 'Best eligible supplier quote, its increase against the current charge, and every percentage claimed in visible mail or chat.',
    'approval': 'Policy, VP and finance sign-offs, limit check, pause instruction.',
    'followup': 'Task owner, handoff, promise time, reservation state and receipt.',
    'next_action': 'The next action, the reminder proposal and the template drafts with their leak checks.',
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
    if ctx.allowed:
        out['staff'] = staff_names(ctx)
    for rid in record_ids:
        out['evidence:' + rid] = evidence(ctx, rid)
    return out

