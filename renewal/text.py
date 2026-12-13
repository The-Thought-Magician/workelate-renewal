"""Meaning-based reading of agreement text, charge lines and mail addresses; all keyword sets live here."""
from __future__ import annotations

import re
import sys
from collections import namedtuple
from fractions import Fraction
from functools import lru_cache

from .load import parse_time

CACHE_SIZE = 256
LOT_WORDS = ('schedule', 'lot')
LOT_STOP = frozenset('the a an of and to is are for no number code ref id followed by with this that shall applies under'.split())
DESK_WORDS = frozenset('booking reservation reservations reserve hold desk book'.split())
CUTOFF_WORDS = frozenset('cut-off cutoff deadline before by'.split())
SENDER_WORDS = frozenset('offer offers quote quotes quoted quotation quotations tender tenders proposal proposals'.split())

EXCLUDED = re.compile(r'\b(?:gps|tracking|tax|taxes|gst|vat|deposit|refundable|fit-out|fitout|fit out)\b')
OPTIONAL = re.compile(r'\boptional\b')
KINDS = (
    ('credit', re.compile(r'\bcredit\b')),
    ('standby', re.compile(r'\bstandby\b')),
    ('dispatch', re.compile(r'\bdispatch\b')),
    ('mobilisation', re.compile(r'\b(?:mobili[sz]ation|set-up|setup|set up)\b')),
    ('fleet', re.compile(r'\bfleet\b')),
)
MONTHLY = frozenset('month monthly pm mo'.split())
YEARLY = frozenset('year yearly annual annually pa'.split())
ONCE = frozenset('once onetime'.split())
ONCE_PHRASES = ('one time', 'one off')

EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
STAMP = re.compile(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?')
LOT = re.compile(r'\b(?:%s)\b(?:\s+code)?\s*[:#=]?\s*([A-Za-z0-9][\w-]*)' % '|'.join(LOT_WORDS), re.I)
SENTENCES = re.compile(r'(?<=[.!?;])\s+|\n+')
LINE = re.compile(r'^\s*([^|:\d₹]+?)\s*[|:]\s*(?:inr|rs\.?|₹)?\s*(\d[\d,]*(?:\.\d+)?)\s*[|/,-]?\s*(.*?)\s*$', re.I)


Charge = namedtuple('Charge', 'kind amount term')
SourceTerms = namedtuple('SourceTerms', 'lot desk cutoff sender')

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import List, Optional, Tuple


def warn(ref: str, message: str) -> None:
    print('rules: %s: %s' % (ref, message), file=sys.stderr)


def addresses(text: str) -> List[str]:
    """Lower-case email addresses in a header value such as `Name <a@b.example>`."""
    return [a.lower() for a in EMAIL.findall(text)] or [text.strip().lower()]


def words(text: str) -> frozenset:
    return frozenset(re.findall(r"[a-z]+(?:-[a-z]+)?", text.lower()))


def find_lot(text: str) -> Optional[str]:
    codes = [m.group(1).rstrip('-') for m in LOT.finditer(text) if m.group(1).lower() not in LOT_STOP]
    return next((c for c in codes if any(ch.isdigit() for ch in c)), codes[0] if codes else None)


def find_stamp(sentence: str) -> Optional[int]:
    found = STAMP.search(sentence)
    return parse_time(found.group(0).replace(' ', 'T')) if found else None


@lru_cache(maxsize=CACHE_SIZE)
def source_terms(ref: str, text: str, typed: Tuple[Optional[str], ...]) -> SourceTerms:
    """Schedule code, booking desk, cut-off and supplier sender: typed fields first, else by sentence role."""
    lot, desk, cutoff, sender = typed
    sentences = [s for s in SENTENCES.split(text) if s.strip()]
    if sender is None:
        sender = next((a for s in sentences if words(s) & SENDER_WORDS and not STAMP.search(s) for a in EMAIL.findall(s)), None)
    desk_sentence = next((s for s in sentences if EMAIL.search(s) and STAMP.search(s) and not words(s) & SENDER_WORDS), None)
    if desk_sentence is None:
        desk_sentence = next((s for s in sentences if EMAIL.search(s) and words(s) & DESK_WORDS and not words(s) & SENDER_WORDS), None)
    if desk is None and desk_sentence is not None:
        desk = EMAIL.search(desk_sentence).group(0)
    if cutoff is None:
        near = ([desk_sentence] if desk_sentence else []) + [s for s in sentences if words(s) & CUTOFF_WORDS]
        stamped = next((s for s in near if STAMP.search(s)), None)
        cutoff = find_stamp(stamped) if stamped else None
    else:
        cutoff = parse_time(cutoff)
    found = SourceTerms(lot or find_lot(text), desk and desk.lower(), cutoff, sender and sender.lower())
    for name, value in found._asdict().items():
        if value is None:
            warn(ref, 'no %s found in the agreement text' % name)
    return found


def classify(label: str) -> Optional[str]:
    """Charge kind of a label, or None for exclusions and unknown labels."""
    label = label.lower()
    if EXCLUDED.search(label):
        return None
    for kind, pattern in KINDS:
        if pattern.search(label):
            if OPTIONAL.search(label) and kind != 'dispatch':
                return None
            return kind
    return None


def term_of(printed: str) -> Optional[str]:
    """`month`, `year` or `once` for a printed term, else None."""
    tokens = words(printed)
    flat = printed.lower().replace('-', ' ')
    if tokens & ONCE or any(p in flat for p in ONCE_PHRASES):
        return 'once'
    if tokens & MONTHLY:
        return 'month'
    if tokens & YEARLY:
        return 'year'
    return None


@lru_cache(maxsize=CACHE_SIZE)
def charges(text: str, ref: str = '?') -> Tuple[Charge, ...]:
    """Counted priced lines; a line whose term is not recognised is reported and left out."""
    out = []
    for line in text.split('\n'):
        found = LINE.match(line)
        kind = classify(found.group(1)) if found else None
        if kind is None:
            continue
        term = term_of(found.group(3))
        if term is None:
            warn(ref, 'unknown term %r on line %r, line excluded' % (found.group(3), line.strip()))
            continue
        out.append(Charge(kind, Fraction(found.group(2).replace(',', '')), term))
    return tuple(out)


@lru_cache(maxsize=CACHE_SIZE)
def yearly(text: str, kind: str, ref: str = '?') -> Fraction:
    """Recurring charge of a kind over 12 months: monthly lines times 12, yearly lines as printed."""
    return sum((c.amount * (12 if c.term == 'month' else 1) for c in charges(text, ref) if c.kind == kind and c.term != 'once'), Fraction(0))


@lru_cache(maxsize=CACHE_SIZE)
def once(text: str, kind: str, ref: str = '?') -> Fraction:
    """Sum of a kind's lines as printed, whatever their term."""
    return sum((c.amount for c in charges(text, ref) if c.kind == kind), Fraction(0))
