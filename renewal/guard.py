"""Check a model's text against this turn's facts; on any failure show the fact lines instead."""
from __future__ import annotations

import re

from .facts import ID_SHAPE, Fact, build, lines, words

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

    Results = Dict[str, Dict[str, Any]]

SIGN_OFF = re.compile(r'(?:VP|Finance) sign-off')
WORD_TOKEN = re.compile(r'[a-z]+')
STAMP = re.compile(r'\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?')
NUMBER = re.compile(r'(?P<cur>(?:inr|rs\.?|₹)\s*)?(?P<num>\d[\d,]*(?:\.\d+)?)(?P<unit>\s*(?:%|percent\b|per cent\b|bps\b|basis points\b|lakh\b|crore\b))?', re.I)
UNIT_SCALE = {'lakh': 100000, 'crore': 10000000}
MONEY_FLOOR = 1000
SENTENCE = re.compile(r'(?<=[.!?])\s+(?=[A-Z])|\n')
NEGATION = re.compile(r"\b(?:not|no|never|without)\b|n't|\byet to\b")
YES_NO = {'reserved': {'reserved', 'booked', 'secured', 'held'}, 'cleared': {'cleared', 'approved'}, 'paused': {'paused'}}
QUOTED = {'said', 'says', 'say', 'decision'}
LIMIT = r'(?:(?:the|a|its|any|policy|year-one|increase) )*limits?'
OVER = re.compile(r'\b(?:over|exceeds?|exceeded) ' + LIMIT)
WITHIN = re.compile(r'\bwithin ' + LIMIT)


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


def attributed(sentence: str, signers: Iterable[str]) -> bool:
    return re.search(r'\b(?:finance|vp)\b', sentence.lower()) is not None or any(mentions(sentence, a) for n in signers for a in aliases(n))


def claims_flag(sentence: str, topic: str, signers: Iterable[str] = ()) -> Optional[bool]:
    """What the sentence says about a yes/no topic: its key word, or over/within the limit, read as true unless the sentence has a negation word;
    a cleared or approved word given to a named signer, finance or the VP says nothing about this quote."""
    low = sentence.lower()
    if topic == 'over':
        hit = OVER.search(low) or WITHIN.search(low)
        return None if not hit else bool(OVER.search(low)) != bool(NEGATION.search(low))
    if topic == 'cleared' and attributed(sentence, signers):
        return None
    tokens = WORD_TOKEN.findall(low)
    if not any(t in YES_NO[topic] and (i == 0 or tokens[i - 1] not in QUOTED) for i, t in enumerate(tokens)):
        return None
    return not NEGATION.search(low)


def aliases(name: str) -> List[str]:
    return [name] + [t for t in name.split() if len(t) >= 3]


def mentions(sentence: str, name: str) -> bool:
    return re.search(r'\b%s\b' % re.escape(name), sentence) is not None


def violations(text: str, book: List[Fact], message: str = '', staff: Iterable[str] = ()) -> List[str]:
    """Figures, record IDs and person names must come from a fact line whose label words the same sentence uses;
    a staff name no fact line gives is rejected; a sentence on reserved, cleared, paused or over the limit must match that fact's yes or no
    (a negation word in the sentence flips it)."""
    known = {t for f in book for t in ids_in(f.line)}
    said = allowed_values(message)
    own = [(f, allowed_values(f.line), ids_in(f.line)) for f in book]
    bad = ['unknown id ' + t for t in sorted(ids_in(text) - known)]
    people: Dict[str, List[Fact]] = {}
    for f in book:
        for name in f.names:
            people.setdefault(name, []).append(f)
    signers = [n for f in book if SIGN_OFF.match(f.line) for n in f.names]
    bad += ['unknown person ' + n for n in sorted(set(staff) - set(people)) if mentions(text, n) and not mentions(message, n)]
    for sentence in sentences(text):
        for name, home in sorted(people.items()):
            if any(mentions(sentence, a) for a in aliases(name)) and not any(shares(sentence, f.keys) for f in home):
                bad.append('person %s is not labelled like its fact: %s' % (name, home[0].line.split(':')[0]))
        for f in book:
            if f.flag and claims_flag(sentence, f.flag[0], signers) not in (None, f.flag[1]):
                bad.append('sentence disagrees with the fact: %s' % f.line.split(';')[0])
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


def guard(text: str, results: Results, message: str = '', staff: Iterable[str] = ()) -> Tuple[str, bool, List[str]]:
    """(text to show, whether the model text passed, reasons); a failing text is replaced by the fact lines."""
    bad = violations(text, build(results), message, staff)
    if bad or not text.strip():
        return template(results), False, bad or ['empty']
    return text, True, []
