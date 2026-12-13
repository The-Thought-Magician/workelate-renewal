"""Labelled one-line facts built in code from the tool results; the model sees only these."""
from __future__ import annotations

import re
from collections import namedtuple

from .fmt import ACTIONS, clock_of, inr, reminder_text

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

    Results = Dict[str, Dict[str, Any]]

Fact = namedtuple('Fact', 'line keys flag names', defaults=(None, frozenset()))

WORD = re.compile(r'[a-z]+')
ID_SHAPE = re.compile(r'\b[a-z]{1,4}[0-9a-f]{12}\b')
EMAIL = re.compile(r'\S+@\S+')
STOP = frozenset('''about after also annual been charge does from have into kept only that their them then there these this those through
                    updated what when where which while with year your'''.split())
RECORD_CAP = 400
HOLD_REJECTS = 6
CLAIM = {'claimed', 'claim', 'claims', 'says', 'said', 'stated', 'mail', 'email', 'message'}


def words(text: str) -> Set[str]:
    return set(WORD.findall(text.lower()))


def fact(line: str, *keys: str, flag: Optional[Tuple[str, bool]] = None, names: Iterable[str] = ()) -> Fact:
    """A line, its label words, an optional (topic, yes/no) the guard enforces, and the person names it gives."""
    own = words(ID_SHAPE.sub(' ', EMAIL.sub(' ', line))) - words(' '.join(n for n in names if n))
    return Fact(line, frozenset(w for k in keys for w in words(k)) | {w for w in own if len(w) >= 4 and w not in STOP}, flag, frozenset(names))


def person(name: Optional[str], who: str) -> str:
    return '%s (%s)' % (name, who) if name else who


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


def approval_facts(s: Dict[str, Any], limits: Dict[str, Any], votes: Dict[str, Any], quote: Optional[str]) -> List[Fact]:
    sign = 'sign signoff approval approved vp finance said decision'
    out = []
    if limits:
        line = 'Policy %s: increase limit %s, year-one limit %s' % (s['policy'], percent(limits['max_bps'] / 100), inr(limits['year_one_limit']))
        flag = None
        if quote:
            line += '; quote %s %s a limit' % (quote, 'is over' if s['over_limit'] else 'is within')
            flag = ('over', bool(s['over_limit']))
        out.append(fact(line, 'policy limit limits over within increase year one quote', flag=flag))
    if quote and limits:
        for label, key in (('VP', 'vp'), ('Finance', 'finance')):
            vote = votes.get(key)
            if vote:
                who = person(vote['name'], vote['by'])
                out.append(fact('%s sign-off %s: %s said %s' % (label, vote['id'], who, vote['decision']), sign, names=[vote['name']] if vote['name'] else []))
            else:
                out.append(fact('%s sign-off: none on this quote' % label, sign))
        out.append(fact('Cleared for this quote: %s' % ('yes' if s['cleared'] else 'no'), 'cleared clear approval approved policy quote', flag=('cleared', bool(s['cleared']))))
    if s['instruction']:
        tail = 'latest VP instruction %s' % s['instruction']
    else:
        tail = 'no VP instruction on this task'
    out.append(fact('Supplier contact paused: %s (%s)' % ('yes' if s['paused'] else 'no', tail),
                    'pause paused instruction supplier contact vp', flag=('paused', bool(s['paused']))))
    return out


def reserved_fact(a: Optional[Dict[str, Any]], f: Dict[str, Any]) -> List[Fact]:
    keys = 'reserved reservation reserve booked book buses bus secured hold request receipt confirmation desk cut-off cutoff late kept promise'
    follow = f.get('followup')
    if not follow:
        return [fact('Buses reserved: cannot say; the agreement text gives no desk, schedule code or cut-off', keys)] if a else []
    if follow['receipt']:
        line = 'Buses reserved: yes; HOLD mail %s reached %s at %s, %s against the promise due %s' % (
            follow['receipt'], a['desk'], clock_of(f.get('receipt_at')), follow['state'], clock_of(follow['due']))
        return [fact(line, keys, flag=('reserved', True))]
    line = 'Buses reserved: no; no valid HOLD request has reached %s before the cut-off %s' % (a['desk'], clock_of(a['cutoff']))
    return [fact(line, keys, flag=('reserved', False))]


def followup_facts(f: Dict[str, Any], names: Dict[str, Any]) -> List[Fact]:
    name = names.get(f['owner'])
    who = person(name, f['owner'])
    tail = 'through accepted handoff %s' % f['handoff'] if f['handoff'] else 'the task owner; no handoff has been accepted'
    return [fact('Responsible now: %s, %s' % (who, tail), 'responsible now owner owns own follow followup handoff accepted task promise overdue reservation '
                  'needs must should send sends sending request hold act remind reminder before next',
                names=[name] if name else []),
           fact('Reservation promise: due %s, state %s' % (clock_of(f['due']), f['state']), 'reservation promise promised due state overdue late open kept expired')]


def hold_facts(rejected: List[Dict[str, Any]]) -> List[Fact]:
    out = []
    for r in rejected[:HOLD_REJECTS]:
        if r['table'] == 'mail':
            text = 'Hold mail %s not counted: %s' % (r['id'], r['reason'])
            out.append(fact(text, 'hold mail counted receipt', text))
    return out


def next_facts(n: Dict[str, Any], drafts: Dict[str, Any]) -> List[Fact]:
    out = [fact('Next action: %s' % ACTIONS[n['action']], 'next action should hold request send desk do now escalate pause closed review price secured cut-off'),
           fact('Reminder%s: %s' % (' ' + n['ledger'] if n['ledger'] else '', reminder_text(n['reminder'], n['ring'])), 'reminder ledger ring keep create replace cancel remind')]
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
    f = results.get('followup', {})
    out += reserved_fact(a, f)
    if f.get('followup'):
        out += followup_facts(f['followup'], f.get('names') or {})
    if a:
        out += agreement_facts(a)
    if p:
        out += price_facts(p, claims)
    elif a:
        out.append(fact('Quote: no valid quote is on record yet', 'quote offer price'))
    ap = results.get('approval', {})
    if ap.get('approval'):
        out += approval_facts(ap['approval'], ap.get('limits') or {}, ap.get('votes') or {}, p and p['quote'])
    out += hold_facts(f.get('rejected') or [])
    n = results.get('next_action', {})
    if n.get('next'):
        out += next_facts(n['next'], n.get('drafts') or {})
    seen = results.get('who_can_see', {})
    if seen.get('viewers'):
        out.append(fact('Task %s; people with access: %s' % (seen['task'], ', '.join(person(v.get('name'), v['viewer']) for v in seen['viewers'])),
                        'task access people viewers who see can', names=[v['name'] for v in seen['viewers'] if v.get('name')]))
    for name, result in results.items():
        if name.startswith('evidence:'):
            out.append(record_fact(name[len('evidence:'):], result))
    return out


def lines(book: List[Fact]) -> List[str]:
    return [f.line for f in book]
