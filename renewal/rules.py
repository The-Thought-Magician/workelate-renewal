"""Pure functions from a View to each of the five result groups."""
from __future__ import annotations

from fractions import Fraction

from .text import addresses, once, source_terms, yearly
from .view import in_force, latest, seen

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, List, Optional

    from .load import Record
    from .view import View

    Terms = Dict[str, Any]

PAUSE = 'Pause supplier contact'
REMIND_BEFORE = 15 * 60


def whole(value: Fraction) -> int:
    """Round to the nearest integer, halves away from zero."""
    quotient = (2 * abs(value.numerator) + value.denominator) // (2 * value.denominator)
    return quotient if value >= 0 else -quotient


def documents(v: View) -> List[Record]:
    return [d for d in seen(v, 'documents') if in_force(v, d)]


def contract(v: View, task: Record) -> Optional[Terms]:
    """The signed source with the chosen rider per series and the terms read from its text."""
    docs = documents(v)
    source = next((d for d in docs if d['id'] == task['source']), None)
    if source is None:
        return None
    found = source_terms(source['id'], source['text'], tuple(source.get(f) for f in ('lot', 'desk', 'cutoff', 'sender')))
    series: Dict[Any, List[Record]] = {}
    for d in docs:
        if d['kind'] == 'amendment' and d['parent'] == source['id'] and d['status'] == 'signed':
            series.setdefault(d.get('series'), []).append(d)
    riders = [latest(group) for group in series.values()]
    original = yearly(source['text'], 'fleet', source['id'])
    current = original + sum((yearly(r['text'], 'standby', r['id']) - yearly(r['text'], 'credit', r['id']) for r in riders), Fraction(0))
    return {'source': source['id'], 'riders': sorted(r['id'] for r in riders), 'lot': found.lot, 'desk': found.desk,
            'sender': found.sender, 'cutoff': found.cutoff, 'original': whole(original), 'current': whole(current)}


def quote(v: View, terms: Terms) -> Optional[Terms]:
    """The highest eligible revision, with the latest qualifying supplier email carrying it."""
    if terms['lot'] is None or terms['sender'] is None:
        return None
    eligible = {d['id']: d for d in documents(v)
                if d['kind'] == 'quotation' and d['status'] == 'issued' and d['parent'] == terms['source']
                and d.get('lot') == terms['lot'] and (d.get('ends_s') is None or v.t < d['ends_s'])}
    pairs = [(eligible[f], m) for m in seen(v, 'mail')
             if m['delivery'] == 'received' and terms['sender'] in addresses(m['sender'])
             for f in m['files'] if f in eligible]
    best = max(pairs, key=lambda p: (p[0]['revision'], p[1]['at_s'], p[1]['_n']), default=None)
    if best is None:
        return None
    doc, letter = best
    annual = whole(yearly(doc['text'], 'fleet', doc['id']) + yearly(doc['text'], 'dispatch', doc['id']))
    increase = annual - terms['current']
    bps = whole(Fraction(10000 * increase, terms['current'])) if terms['current'] else None
    return {'quote': doc['id'], 'letter': letter['id'], 'annual': annual, 'increase': increase, 'bps': bps,
            'year_one': annual + whole(once(doc['text'], 'mobilisation', doc['id']))}


def approval(v: View, task: Record, terms: Terms, price: Optional[Terms]) -> Terms:
    policy = latest(seen(v, 'policy'))
    out: Terms = {'instruction': None, 'paused': False, 'policy': None, 'vp': None, 'finance': None,
                  'over_limit': False, 'cleared': False}
    if policy is None:
        return out
    out['policy'] = policy['id']
    chats = [c for c in seen(v, 'chat') if c['writer'] == policy['vp'] and c['link'] == task['id']]
    instruction = latest(chats)
    if instruction is not None:
        out['instruction'] = instruction['id']
        out['paused'] = instruction['text'].startswith(PAUSE)
    if price is None:
        return out
    votes = seen(v, 'signoffs')
    vp = latest([s for s in votes if s['quote'] == price['quote'] and s['by'] == policy['vp']])
    finance = latest([s for s in votes if s['quote'] == price['quote'] and s['by'] == policy['finance']])
    out['vp'], out['finance'] = vp and vp['id'], finance and finance['id']
    out['over_limit'] = bool(price['increase'] * 10000 > policy['max_bps'] * terms['current']
                             or price['year_one'] > policy['year_one_limit'])
    vp_ok = vp is not None and vp['decision'] in (('exception',) if out['over_limit'] else ('approved', 'exception'))
    out['cleared'] = vp_ok and finance is not None and finance['decision'] == 'cleared'
    return out


def owner_at(v: View, task: Record, moment: int) -> str:
    accepted = [h for h in seen(v, 'handoffs') if h['task'] == task['id'] and h['status'] == 'accepted' and h['at_s'] <= moment]
    handoff = latest(accepted)
    return handoff['to'] if handoff else task['owner']


def receipt(v: View, task: Record, terms: Terms) -> Optional[Record]:
    """The first delivered HOLD from the owner then, or the lead, to the desk inside the window."""
    prefix = 'HOLD %s / ' % terms['lot']
    emails: Dict[str, List[str]] = {}

    def email(who: str) -> List[str]:
        if who not in emails:
            person = v.store.staff(v.org, who)
            emails[who] = addresses(person['email']) if person else []
        return emails[who]

    hits = [m for m in seen(v, 'mail')
            if m['delivery'] == 'delivered' and terms['desk'] in addresses(m['to'])
            and task['at_s'] <= m['at_s'] < terms['cutoff'] and m['body'].startswith(prefix)
            and set(addresses(m['sender'])) & set(email(owner_at(v, task, m['at_s'])) + email(v.viewer))]
    return min(hits, key=lambda m: (m['at_s'], m['_n']), default=None)


def followup(v: View, task: Record, terms: Terms) -> Optional[Terms]:
    if terms['lot'] is None or terms['desk'] is None or terms['cutoff'] is None:
        return None
    accepted = [h for h in seen(v, 'handoffs') if h['task'] == task['id'] and h['status'] == 'accepted']
    handoff = latest(accepted)
    hit = receipt(v, task, terms)
    if hit is not None:
        state = 'kept' if hit['at_s'] <= task['due_s'] else 'late'
    elif v.t <= task['due_s']:
        state = 'open'
    elif v.t < terms['cutoff']:
        state = 'overdue'
    else:
        state = 'expired'
    return {'owner': handoff['to'] if handoff else task['owner'], 'handoff': handoff and handoff['id'],
            'due': task['due_s'], 'state': state, 'receipt': hit and hit['id']}


def next_action(v: View, task: Record, follow: Terms, approved: Terms) -> Terms:
    """First applicable action plus the reminder-ledger proposal."""
    ledger = latest([r for r in seen(v, 'reminders') if r['task'] == task['id']])
    live = ledger if ledger is not None and ledger['status'] == 'open' else None
    if follow['receipt'] is not None:
        action = 'closed'
    elif follow['state'] == 'expired':
        action = 'escalate'
    elif approved['paused']:
        action = 'pause_contact'
    elif approved['cleared']:
        action = 'review_price'
    else:
        action = 'request_hold'
    ring: Optional[int] = None
    if follow['receipt'] is not None or follow['state'] == 'expired':
        reminder = 'cancel' if live else 'none'
    else:
        ring = follow['due'] - REMIND_BEFORE
        if live is None:
            reminder = 'create'
        else:
            reminder = 'keep' if live['owner'] == follow['owner'] and live['due_s'] == ring else 'replace'
    return {'action': action, 'reminder': reminder, 'ring': ring, 'ledger': ledger and ledger['id']}
