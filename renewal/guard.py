"""Check a model's text against this turn's tool results; on any failure show the plain template instead."""
from __future__ import annotations

import json
import re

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


def facts(results: Results) -> Tuple[Set[str], Set[float], Set[float]]:
    """Record IDs, amounts and percentages that the tool results contain."""
    dump = json.dumps(results, ensure_ascii=False)
    amounts = {abs(v) for v, _, _ in numbers_in(dump.replace('\\n', ' '))}
    amounts |= {abs(float(x)) for x in re.findall(r'(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])', dump)}
    percents = set()
    for result in results.values():
        bps = result.get('price', {}).get('bps') if isinstance(result.get('price'), dict) else None
        if isinstance(bps, (int, float)):
            percents.add(abs(bps) / 100)
    return ids_in(dump), amounts, percents


def violations(text: str, results: Results) -> List[str]:
    known, amounts, percents = facts(results)
    bad = ['unknown id ' + t for t in sorted(ids_in(text) - known)]
    for value, kind, flagged in numbers_in(text):
        if not flagged:
            continue
        if kind == 'pct':
            ok = any(abs(abs(value) - p) < 0.005 for p in percents)
        elif kind == 'bps':
            ok = any(abs(abs(value) - p * 100) < 0.5 for p in percents)
        else:
            ok = any(abs(abs(value) - a) < 0.5 for a in amounts)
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
        lines.append('Agreement %s, lot %s: current annual charge INR %s (original INR %s). Booking desk %s, cut-off %s.'
                     % (a['source'], a['lot'], format(a['current'], ','), format(a['original'], ','), a['desk'], a['cutoff']))
    p = results.get('price', {}).get('price')
    if p:
        lines.append('Best valid quote %s (letter %s): annual INR %s, an increase of INR %s (%s), year one INR %s.'
                     % (p['quote'], p['letter'], format(p['annual'], ','), format(p['increase'], ','),
                        percent(p['bps']) if p['bps'] is not None else 'n/a', format(p['year_one'], ',')))
    elif a:
        lines.append('No valid quote is on record yet.')
    s = results.get('approval', {}).get('approval')
    if s:
        lines.append('Policy %s: VP sign-off %s, finance sign-off %s, over limit %s, cleared %s, supplier contact paused %s.'
                     % (s['policy'], s['vp'] or 'none', s['finance'] or 'none', 'yes' if s['over_limit'] else 'no',
                        'yes' if s['cleared'] else 'no', 'yes' if s['paused'] else 'no'))
    f = results.get('followup', {}).get('followup')
    if f:
        lines.append('Reservation: owner %s, promised by %s, state %s, receipt %s.' % (f['owner'], f['due'], f['state'], f['receipt'] or 'none'))
    n = results.get('next_action', {}).get('next')
    if n:
        lines.append('Next action: %s. Reminder: %s%s.' % (n['action'], n['reminder'], ' at ' + n['ring'] if n['ring'] else ''))
    return '\n'.join(lines) or 'There is nothing to show for this task at this time.'


def guard(text: str, results: Results) -> Tuple[str, bool, List[str]]:
    """(text to show, whether the model text passed, reasons); a failing text is replaced by the template."""
    bad = violations(text, results)
    if bad or not text.strip():
        return template(results), False, bad or ['empty']
    return text, True, []
