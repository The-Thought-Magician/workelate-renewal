"""Check a model's text against this turn's tool results; on any failure show the plain template instead."""
from __future__ import annotations

import json
import re

from .fmt import clock_of, inr

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, List, Set, Tuple

    Results = Dict[str, Dict[str, Any]]

ID_SHAPE = re.compile(r'\b[a-z]{1,4}[0-9a-f]{12}\b')
STAMP = re.compile(r'\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?')
NUMBER = re.compile(r'(?P<cur>(?:inr|rs\.?|₹)\s*)?(?P<num>\d[\d,]*(?:\.\d+)?)(?P<unit>\s*(?:%|percent\b|per cent\b|bps\b|basis points\b|lakh\b|crore\b))?', re.I)
UNIT_SCALE = {'lakh': 100000, 'crore': 10000000}
MONEY_FLOOR = 1000


def ids_in(text: str) -> Set[str]:
    return {t for t in ID_SHAPE.findall(text) if any(c.isdigit() for c in t)}


def strip_noise(text: str) -> str:
    return STAMP.sub(' ', ID_SHAPE.sub(' ', text))


def numbers_in(text: str) -> List[Tuple[float, str, bool]]:
    """(value, kind, flagged) for each number: kind is pct, bps or amount; flagged numbers must match a tool result."""
    out = []
    for m in NUMBER.finditer(strip_noise(text)):
        value = float(m.group('num').replace(',', ''))
        unit = (m.group('unit') or '').strip().lower()
        if unit in ('%', 'percent', 'per cent'):
            out.append((value, 'pct', True))
        elif unit in ('bps', 'basis points'):
            out.append((value, 'bps', True))
        else:
            value *= UNIT_SCALE.get(unit, 1)
            out.append((value, 'amount', bool(m.group('cur')) or bool(unit) or value >= MONEY_FLOOR))
    return out


def facts(results: Results, message: str = '') -> Tuple[Set[str], Set[float]]:
    """Record IDs in the tool results, and every figure in them or in the user's message."""
    dump = json.dumps(results, ensure_ascii=False)
    figures = strip_noise(dump)
    allowed = {abs(v) for v, _, flagged in numbers_in(figures.replace('\\n', ' ')) if flagged}
    allowed |= {abs(float(x)) for x in re.findall(r'(?<![\w.])(?<!\d,)-?\d+(?:\.\d+)?(?![\w.]|,\d)', figures)}
    allowed |= {abs(v) for v, _, _ in numbers_in(message)}
    return ids_in(dump), allowed


def violations(text: str, results: Results, message: str = '') -> List[str]:
    known, allowed = facts(results, message)
    bad = ['unknown id ' + t for t in sorted(ids_in(text) - known)]
    for value, kind, flagged in numbers_in(text):
        if not flagged:
            continue
        value = abs(value)
        if kind == 'pct':
            ok = any(abs(value - a) < 0.005 or abs(value * 100 - a) < 0.5 for a in allowed)
        elif kind == 'bps':
            ok = any(abs(value - a) < 0.5 or abs(value / 100 - a) < 0.005 for a in allowed)
        else:
            ok = any(abs(value - a) < 0.5 for a in allowed)
        if not ok:
            bad.append('unsupported number %s' % value)
    return bad


def percent(bps: Any) -> str:
    return ('%.2f' % (bps / 100)).rstrip('0').rstrip('.') + '%'


def template(results: Results) -> str:
    """Plain explanation built only from the tool results."""
    if any(r.get('refused') for r in results.values()):
        return 'You do not have access to this task, so nothing can be shown.'
    lines = []
    a = results.get('agreement', {}).get('agreement')
    if a:
        lines.append('Agreement %s, lot %s: current annual charge %s (original %s). Booking desk %s, cut-off %s.'
                     % (a['source'], a['lot'], inr(a['current']), inr(a['original']), a['desk'], clock_of(a['cutoff'])))
    p = results.get('price', {}).get('price')
    if p:
        lines.append('Best valid quote %s (letter %s): annual %s, an increase of %s (%s), year one %s.'
                     % (p['quote'], p['letter'], inr(p['annual']), inr(p['increase']),
                        percent(p['bps']) if p['bps'] is not None else 'n/a', inr(p['year_one'])))
    elif a:
        lines.append('No valid quote is on record yet.')
    s = results.get('approval', {}).get('approval')
    if s:
        lines.append('Policy %s: VP sign-off %s, finance sign-off %s, over limit %s, cleared %s, supplier contact paused %s.'
                     % (s['policy'], s['vp'] or 'none', s['finance'] or 'none', 'yes' if s['over_limit'] else 'no',
                        'yes' if s['cleared'] else 'no', 'yes' if s['paused'] else 'no'))
    f = results.get('followup', {}).get('followup')
    if f:
        lines.append('Reservation: owner %s, promised by %s, state %s, receipt %s.' % (f['owner'], clock_of(f['due']), f['state'], f['receipt'] or 'none'))
    n = results.get('next_action', {}).get('next')
    if n:
        lines.append('Next action: %s. Reminder: %s%s.' % (n['action'], n['reminder'], ' at ' + clock_of(n['ring']) if n['ring'] else ''))
    return '\n'.join(lines) or 'There is nothing to show for this task at this time.'


def guard(text: str, results: Results, message: str = '') -> Tuple[str, bool, List[str]]:
    """(text to show, whether the model text passed, reasons); a failing text is replaced by the template."""
    bad = violations(text, results, message)
    if bad or not text.strip():
        return template(results), False, bad or ['empty']
    return text, True, []
