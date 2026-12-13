"""Code templates for the owner reminder and the supplier hold request; nothing here is ever sent."""
from __future__ import annotations

import re
from collections import namedtuple
from datetime import datetime

from .load import IST

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import List, Optional

Draft = namedtuple('Draft', 'kind to subject body')

MARK = 'SIMULATION ONLY - this draft is never sent.'
LEAKY = re.compile(
    r'%|\d\s*(?:k|lakh|lakhs|crore|crores)\b|[₹$]|\b(?:inr|rs|rupee|rupees|bps|percent|percentage|per\s*cent|basis|price|prices|priced|'
    r'pricing|quote|quotes|quoted|amount|amounts|cost|costs|rate|rates|increase|limit|limits|policy|policies|approve|approved|'
    r'approves|approval|approvals|sign-off|sign-offs|signoff|signoffs|sign\s+off|signed\s+off|cleared|clearance|finance|vp|'
    r'exception|budget|fee|fees|charge|charges|discount)\b', re.I)


def clock(iso: str) -> str:
    """`14 Dec 15:15 IST` for an ISO timestamp, whatever its offset."""
    moment = datetime.fromisoformat(iso).astimezone(IST)
    return '%d %s %s IST' % (moment.day, moment.strftime('%b'), moment.strftime('%H:%M'))


def leaks(text: str) -> List[str]:
    """Words or symbols in a draft that would expose money, limits, policy or approvals."""
    return [found.group(0) for found in LEAKY.finditer(text)]


def reminder(owner: str, ring: str, due: str, task: str, mode: str, now: Optional[str] = None) -> Draft:
    """Internal reminder for the task owner; `mode` is create, replace or keep."""
    lines = ['%s, please send the written HOLD request to the booking desk for task %s.' % (owner, task),
             'Ring at %s. The promise is due %s.' % (clock(ring), clock(due))]
    if now is not None and datetime.fromisoformat(ring) <= datetime.fromisoformat(now):
        lines.append('The ring time has already passed: surface this reminder now.')
    lines.append({'create': 'This creates the one reminder for this task.',
                  'replace': 'This replaces the earlier reminder for this task, which had another owner or time.',
                  'keep': 'The existing reminder for this task already matches; nothing changes.'}[mode])
    return Draft('reminder', owner, 'Reminder: HOLD request for task %s' % task, '\n'.join(lines))


def supplier_hold(lot: str, desk: str, owner: str) -> Draft:
    """Capacity-only request to the agreement desk, body starting `HOLD <lot> / `."""
    body = 'HOLD %s / Please keep our reserved bus capacity until the next day, as the agreement allows.\nRegards,\n%s' % (lot, owner)
    return Draft('supplier_hold', desk, 'HOLD %s' % lot, body)


def render(draft: Draft) -> str:
    """The draft as plain text with the simulation mark first."""
    return '%s\nTo: %s\nSubject: %s\n\n%s' % (MARK, draft.to, draft.subject, draft.body)
