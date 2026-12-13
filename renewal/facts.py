"""Labelled one-line facts built in code from the tool results; the model sees only these."""
from __future__ import annotations

import re
from collections import namedtuple

from .fmt import clock_of, inr

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, Iterable, List, Set

    Results = Dict[str, Dict[str, Any]]

Fact = namedtuple('Fact', 'line keys')

WORD = re.compile(r'[a-z]+')
RECORD_CAP = 400
HOLD_REJECTS = 6
ACTIONS = {'request_hold': 'send a written HOLD request to the booking desk'}

CLAIM = {'claimed', 'claim', 'claims', 'says', 'said', 'stated', 'mail', 'email', 'message'}


def words(text: str) -> Set[str]:
    return set(WORD.findall(text.lower()))


def fact(line: str, *keys: str) -> Fact:
    return Fact(line, frozenset(w for k in keys for w in words(k)))


def percent(value: float) -> str:
    return '%g%%' % value


def ids_text(prefix: str, ids: Iterable[str]) -> str:
    return '%s %s' % (prefix, ', '.join(ids))


def agreement_facts(a: Dict[str, Any]) -> List[Fact]:
    riders = a.get('riders') or []
    through = ' with %s' % ids_text('rider', riders) if riders else ''
    return [
        fact('Current annual charge: %s (agreement %s%s)' % (inr(a['current']), a['source'], through), 'current now existing today'),
        fact('Original annual charge: %s (agreement %s)' % (inr(a['original']), a['source']), 'original signed initial before earlier previous'),
        fact('Agreement %s: lot %s, booking desk %s, cut-off %s' % (a['source'], a['lot'], a['desk'], clock_of(a['cutoff'])),
             'agreement lot booking desk cut-off cutoff rider riders deadline'),
    ]


def claim_facts(claims: List[Dict[str, Any]]) -> List[Fact]:
    grouped: Dict[Any, List[Dict[str, Any]]] = {}
    for c in claims:
        grouped.setdefault((c['percent'], bool(c.get('from_supplier'))), []).append(c)
    out = []
    for (pct, supplier), rows in grouped.items():
        relation = {'same': 'matches', 'lower': 'is lower than', 'higher': 'is higher than'}.get(rows[0].get('relation') or '')
        tail = '; it %s the real rise' % relation if relation else ''
        reason, real = rows[0].get('reason'), rows[0].get('computed_percent')
        if reason and real is not None:
            tail = '; it %s; the real rise is %s' % (reason, percent(real))
        found = [r['id'] for r in rows if r.get('id')]
        ids = ids_text('mail', found) if found else ''
        who = "Supplier's claimed rise" if supplier else 'Claimed rise from another sender'
        out.append(fact('%s: %s%s%s' % (who, percent(pct), ' (%s)' % ids if ids else '', tail),
                        ' '.join(CLAIM), 'supplier letter' if supplier else 'other another sender'))
    return out


def price_facts(p: Dict[str, Any], claims: List[Dict[str, Any]]) -> List[Fact]:
    ref = 'quote %s' % p['quote']
    out = [
        fact('Offer annual charge: %s (%s, letter %s)' % (inr(p['annual']), ref, p['letter']), 'offer offered quote quoted letter proposed new price'),
        fact('Offer year-one cost: %s (%s)' % (inr(p['year_one']), ref), 'one first'),
        fact('Real increase over the current charge: %s a year (%s)' % (inr(p['increase']), ref),
             'increase increased rise above higher more up real over extra difference'),
    ]
    if p['bps'] is not None:
        out.append(fact('Real increase as a rate: %s (%d bps) (%s)' % (percent(p['bps'] / 100), p['bps'], ref),
                        'increase increased rise rate percent above higher up real over bps basis offer quote'))
    return out + claim_facts(claims)


def approval_facts(s: Dict[str, Any]) -> List[Fact]:
    sign = 'sign signoff approval approved vp finance'
    return [
        fact('Policy %s: over limit %s, cleared %s' % (s['policy'], 'yes' if s['over_limit'] else 'no', 'yes' if s['cleared'] else 'no'),
             'policy limit over cleared clear approval'),
        fact('VP sign-off: %s' % (s['vp'] or 'none'), sign),
        fact('Finance sign-off: %s' % (s['finance'] or 'none'), sign),
        fact('Supplier contact pause instruction %s: paused %s' % (s['instruction'], 'yes' if s['paused'] else 'no'),
             'pause paused instruction supplier contact'),
    ]


def followup_facts(f: Dict[str, Any], rejected: List[Dict[str, Any]]) -> List[Fact]:
    line = 'Reservation promise: owner %s, due %s, state %s' % (f['owner'], clock_of(f['due']), f['state'])
    if f.get('handoff'):
        line += ', handoff %s' % f['handoff']
    out = [fact(line, 'reservation promise promised owner due state overdue late handoff'),
           fact('HOLD receipt: %s' % (f['receipt'] or 'none'), 'hold receipt secured booked reserved reservation confirmation')]
    for r in rejected[:HOLD_REJECTS]:
        if r['table'] == 'mail':
            text = 'Hold mail %s not counted: %s' % (r['id'], r['reason'])
            out.append(fact(text, 'hold mail counted receipt', text))
    return out


def next_facts(n: Dict[str, Any], drafts: Dict[str, Any]) -> List[Fact]:
    action = ACTIONS.get(n['action'], n['action'].replace('_', ' '))
    ring = ', ring %s' % clock_of(n['ring']) if n['ring'] else ''
    out = [fact('Next action: %s' % action, 'next action should hold request send desk do now'),
           fact('Reminder %s: %s%s' % (n['ledger'], n['reminder'], ring), 'reminder ledger ring keep create replace remind')]
    names = {'reminder': 'Reminder draft', 'supplier_hold': 'Supplier HOLD draft'}
    ready = [names[k] for k in names if (drafts or {}).get(k)]
    if ready:
        out.append(fact('Fixed template drafts ready (never sent): %s' % ', '.join(ready), 'draft drafts template hold reminder supplier'))
    return out


def record_fact(rid: str, result: Dict[str, Any]) -> Fact:
    if not result.get('visible'):
        return fact('Record %s: not visible to this person' % rid, 'record visible found')
    row = result['record']
    body = '; '.join('%s=%s' % (k, str(v).replace('\n', ' ')[:200]) for k, v in row.items() if v not in (None, '', [], {}))
    line = 'Record %s (%s): %s' % (rid, result['table'], body)
    line = line[:RECORD_CAP]
    return fact(line, 'record', line)


def build(results: Results) -> List[Fact]:
    """Fact lines for one turn; empty when the viewer has no access."""
    if any(r.get('refused') for r in results.values()):
        return []
    out: List[Fact] = []
    a = results.get('agreement', {}).get('agreement')
    p = results.get('price', {}).get('price')
    claims = results.get('price', {}).get('claims') or []
    if a:
        out += agreement_facts(a)
    if p:
        out += price_facts(p, claims)
    elif a:
        out.append(fact('Quote: no valid quote is on record yet', 'quote offer price'))
    s = results.get('approval', {}).get('approval')
    if s:
        out += approval_facts(s)
    f = results.get('followup', {})
    if f.get('followup'):
        out += followup_facts(f['followup'], f.get('rejected') or [])
    n = results.get('next_action', {})
    if n.get('next'):
        out += next_facts(n['next'], n.get('drafts') or {})
    seen = results.get('who_can_see', {})
    if seen.get('viewers'):
        out.append(fact('Task %s in room %s; people with access: %s' % (seen['task'], seen['room'], ', '.join(v['viewer'] for v in seen['viewers'])),
                        'task room access people viewers who see'))
    count = results.get('timeline', {}).get('count')
    if count is not None:
        out.append(fact('Visible records for this task: %d' % count, 'records visible timeline count'))
    for name, result in results.items():
        if name.startswith('evidence:'):
            out.append(record_fact(name[len('evidence:'):], result))
    return out


def lines(book: List[Fact]) -> List[str]:
    return [f.line for f in book]
