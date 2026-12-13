"""Pure functions from a View to each of the five result groups."""
import re
from fractions import Fraction
from typing import Any, Dict, List, Optional, Tuple

from .load import Record, parse_time
from .view import View, in_force, latest, seen

LINE = re.compile(r'^\s*(.+?)\s*\|\s*INR\s*([\d,]+(?:\.\d+)?)\s*\|\s*(\w+)\s*$')
LOT = re.compile(r'Schedule (\S+?)\.(?:\s|$)')
DESK = re.compile(r'Write to (\S+) before (\S+) to keep')
SENDER = re.compile(r'Only offers from (\S+) count\.')
PAUSE = 'Pause supplier contact'
REMIND_BEFORE = 15 * 60

Terms = Dict[str, Any]


def whole(value: Fraction) -> int:
    """Round to the nearest integer, halves away from zero."""
    quotient = (2 * abs(value.numerator) + value.denominator) // (2 * value.denominator)
    return quotient if value >= 0 else -quotient


def charges(text: str) -> List[Tuple[str, Fraction, str]]:
    """Priced lines as (lower-case label, INR amount, printed term)."""
    found = (LINE.match(line) for line in text.split('\n'))
    return [(m.group(1).lower(), Fraction(m.group(2).replace(',', '')), m.group(3).lower()) for m in found if m]


def yearly(text: str, label: str) -> Fraction:
    """Recurring charge for the label over 12 months: monthly lines times 12, yearly lines as printed."""
    return sum((a * (12 if term == 'month' else 1) for name, a, term in charges(text) if name == label and term != 'once'), Fraction(0))


def once(text: str, label: str) -> Fraction:
    return sum((a for name, a, _ in charges(text) if name == label), Fraction(0))


def documents(v: View) -> List[Record]:
    return [d for d in seen(v, 'documents') if in_force(v, d)]


def contract(v: View, task: Record) -> Optional[Terms]:
    """The signed source with the chosen rider per series and the terms read from its text."""
    docs = documents(v)
    source = next((d for d in docs if d['id'] == task['source']), None)
    if source is None:
        return None
    lot, desk, sender = LOT.search(source['text']), DESK.search(source['text']), SENDER.search(source['text'])
    if not (lot and desk and sender):
        return None
    series: Dict[Any, List[Record]] = {}
    for d in docs:
        if d['kind'] == 'amendment' and d['parent'] == source['id'] and d['status'] == 'signed':
            series.setdefault(d.get('series'), []).append(d)
    riders = [latest(group) for group in series.values()]
    original = yearly(source['text'], 'fleet')
    current = original + sum((yearly(r['text'], 'standby vehicles') - yearly(r['text'], 'service credit') for r in riders), Fraction(0))
    return {'source': source['id'], 'riders': sorted(r['id'] for r in riders), 'lot': lot.group(1), 'desk': desk.group(1),
            'sender': sender.group(1), 'cutoff': parse_time(desk.group(2)), 'original': whole(original), 'current': whole(current)}


def quote(v: View, terms: Terms) -> Optional[Terms]:
    """The highest eligible revision, with the latest qualifying supplier email carrying it."""
    eligible = {d['id']: d for d in documents(v)
                if d['kind'] == 'quotation' and d['status'] == 'issued' and d['parent'] == terms['source']
                and d.get('lot') == terms['lot'] and (d.get('ends_s') is None or v.t < d['ends_s'])}
    pairs = [(eligible[f], m) for m in seen(v, 'mail')
             if m['delivery'] == 'received' and m['sender'].lower() == terms['sender'].lower()
             for f in m['files'] if f in eligible]
    best = max(pairs, key=lambda p: (p[0]['revision'], p[1]['at_s'], p[1]['_n']), default=None)
    if best is None:
        return None
    doc, letter = best
    annual = whole(yearly(doc['text'], 'fleet') + yearly(doc['text'], 'dispatch'))
    increase = annual - terms['current']
    bps = whole(Fraction(10000 * increase, terms['current'])) if terms['current'] else None
    return {'quote': doc['id'], 'letter': letter['id'], 'annual': annual, 'increase': increase, 'bps': bps,
            'year_one': annual + whole(once(doc['text'], 'mobilisation'))}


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
    emails: Dict[str, Optional[str]] = {}

    def email(who: str) -> Optional[str]:
        if who not in emails:
            person = v.store.staff(v.org, who)
            emails[who] = person['email'].lower() if person else None
        return emails[who]

    hits = [m for m in seen(v, 'mail')
            if m['delivery'] == 'delivered' and m['to'].lower() == terms['desk'].lower()
            and task['at_s'] <= m['at_s'] < terms['cutoff'] and m['body'].startswith(prefix)
            and m['sender'].lower() in (email(owner_at(v, task, m['at_s'])), email(v.viewer))]
    return min(hits, key=lambda m: (m['at_s'], m['_n']), default=None)


def followup(v: View, task: Record, terms: Terms) -> Terms:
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
