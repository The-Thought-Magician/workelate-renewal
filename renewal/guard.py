"""Check a model's text against this turn's facts; on any failure show the fact lines instead."""
from __future__ import annotations

import re

from .facts import Fact, build, lines, words

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, FrozenSet, List, Set, Tuple

    Results = Dict[str, Dict[str, Any]]

ID_SHAPE = re.compile(r'\b[a-z]{1,4}[0-9a-f]{12}\b')
STAMP = re.compile(r'\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?')
NUMBER = re.compile(r'(?P<cur>(?:inr|rs\.?|₹)\s*)?(?P<num>\d[\d,]*(?:\.\d+)?)(?P<unit>\s*(?:%|percent\b|per cent\b|bps\b|basis points\b|lakh\b|crore\b))?', re.I)
UNIT_SCALE = {'lakh': 100000, 'crore': 10000000}
MONEY_FLOOR = 1000
SENTENCE = re.compile(r'(?<=[.!?])\s+(?=[A-Z])|\n')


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


def allowed_values(text: str) -> Set[float]:
    """Every figure in a text: flagged numbers with their units, and every plain number."""
    figures = strip_noise(text)
    allowed = {abs(v) for v, _, flagged in numbers_in(figures.replace('\\n', ' ')) if flagged}
    return allowed | {abs(float(x)) for x in re.findall(r'(?<![\w.])(?<!\d,)-?\d+(?:\.\d+)?(?![\w.]|,\d)', figures)}


def matches(value: float, kind: str, allowed: Set[float]) -> bool:
    if kind == 'pct':
        return any(abs(value - a) < 0.005 or abs(value * 100 - a) < 0.5 for a in allowed)
    if kind == 'bps':
        return any(abs(value - a) < 0.5 or abs(value / 100 - a) < 0.005 for a in allowed)
    return any(abs(value - a) < 0.5 for a in allowed)


def sentences(text: str) -> List[str]:
    return [s for s in SENTENCE.split(text) if s.strip()]


def shares(sentence: str, keys: FrozenSet[str]) -> bool:
    mine = words(strip_noise(sentence))
    return any(a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a))) for a in mine for b in keys)


def violations(text: str, book: List[Fact], message: str = '') -> List[str]:
    """Every figure and record ID must come from a fact line whose label words the same sentence uses."""
    known = {t for f in book for t in ids_in(f.line)}
    said = allowed_values(message)
    own = [(f, allowed_values(f.line), ids_in(f.line)) for f in book]
    bad = ['unknown id ' + t for t in sorted(ids_in(text) - known)]
    for sentence in sentences(text):
        for value, kind, flagged in numbers_in(sentence):
            if not flagged or matches(abs(value), kind, said):
                continue
            home = [f for f, figures, _ in own if matches(abs(value), kind, figures)]
            if not home:
                bad.append('unsupported number %s' % abs(value))
            elif not any(shares(sentence, f.keys) for f in home):
                bad.append('number %s is not labelled like its fact: %s' % (abs(value), home[0].line.split(':')[0]))
        for rid in sorted(ids_in(sentence) & known):
            home = [f for f, _, ids in own if rid in ids]
            if not any(shares(sentence, f.keys) for f in home):
                bad.append('id %s is not labelled like its fact: %s' % (rid, home[0].line.split(':')[0]))
    return bad


def template(results: Results) -> str:
    """The fact lines, built only from the tool results."""
    if any(r.get('refused') for r in results.values()):
        return 'You do not have access to this task, so nothing can be shown.'
    return '\n'.join(lines(build(results))) or 'There is nothing to show for this task at this time.'


def guard(text: str, results: Results, message: str = '') -> Tuple[str, bool, List[str]]:
    """(text to show, whether the model text passed, reasons); a failing text is replaced by the fact lines."""
    bad = violations(text, build(results), message)
    if bad or not text.strip():
        return template(results), False, bad or ['empty']
    return text, True, []
