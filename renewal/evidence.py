"""Evidence for one answer: settling record IDs, turned-down candidates and price claims, read through the same View."""
from __future__ import annotations

import re

from .engine import GROUPS, answer
from .load import format_time
from .rules import approval, contract, followup, owner_at, quote
from .text import addresses, yearly
from .view import View, has_access, in_force, seen

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, List, Optional

    from .load import Record
    from .view import Store

    Explained = Dict[str, Any]

PERCENT = re.compile(r'(\d+(?:\.\d+)?)\s*%')
SAME_WITHIN_BPS = 5


def turned_down(found: List[Dict[str, str]], row: Record, table: str, reason: str) -> None:
    found.append({'id': row['id'], 'table': table, 'reason': reason})


def agreement_rejects(v: View, terms: Dict[str, Any]) -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    chosen = {r['id']: r.get('series') for r in seen(v, 'documents') if r['id'] in terms['riders']}
    for d in seen(v, 'documents'):
        if d['id'] == terms['source']:
            continue
        if d['kind'] == 'amendment':
            if d['parent'] != terms['source']:
                reason = 'other parent'
            elif d['status'] != 'signed':
                reason = 'rider draft, not signed'
            elif not in_force(v, d):
                reason = 'rider not yet in effect (effective %s)' % format_time(d['eff_s'])
            elif d['id'] in chosen:
                continue
            else:
                newer = next(i for i, series in chosen.items() if series == d.get('series'))
                reason = 'superseded in its series by %s' % newer
            turned_down(found, d, 'documents', reason)
        elif d['kind'] == 'agreement':
            turned_down(found, d, 'documents', 'not the signed source of this task')
    return found


def quote_reason(v: View, terms: Dict[str, Any], d: Record) -> Optional[str]:
    if d['status'] != 'issued':
        return 'quote not issued'
    if d['parent'] != terms['source']:
        return 'other parent'
    if d.get('lot') != terms['lot']:
        return 'other lot'
    if not in_force(v, d):
        return 'quote effective later (%s)' % format_time(d['eff_s'])
    if d.get('ends_s') is not None and v.t >= d['ends_s']:
        return 'blocked at access_ends (%s)' % format_time(d['ends_s'])
    return None


def price_rejects(v: View, terms: Dict[str, Any], price: Optional[Dict[str, Any]]) -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    eligible: Dict[str, Record] = {}
    for d in seen(v, 'documents'):
        if d['kind'] != 'quotation':
            continue
        reason = quote_reason(v, terms, d)
        if reason is None:
            eligible[d['id']] = d
        else:
            turned_down(found, d, 'documents', reason)
    if terms['lot'] is None or terms['sender'] is None:
        return found
    best = eligible.get(price['quote']) if price else None
    carriers: Dict[str, List[Record]] = {}
    for m in seen(v, 'mail'):
        qualifies = m['delivery'] == 'received' and terms['sender'] in addresses(m['sender'])
        for f in m['files']:
            if f not in eligible:
                continue
            if qualifies:
                carriers.setdefault(f, []).append(m)
            elif best is not None and f == best['id']:
                turned_down(found, m, 'mail', 'carries the chosen quote but is not a received mail from the agreement\'s supplier sender')
    for f, d in eligible.items():
        if f not in carriers:
            turned_down(found, d, 'documents', 'not attached to a received mail from the agreement\'s supplier sender')
        elif best is not None and f != best['id']:
            turned_down(found, d, 'documents', 'lower revision (r%s, chosen r%s)' % (d['revision'], best['revision']))
        elif best is not None:
            for m in carriers[f]:
                if m['id'] != price['letter']:
                    turned_down(found, m, 'mail', 'older letter for the same revision')
    return found


def approval_rejects(v: View, task: Record, price: Optional[Dict[str, Any]], approved: Dict[str, Any]) -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    policies = seen(v, 'policy')
    if not policies:
        return found
    policy = next(p for p in policies if p['id'] == approved['policy'])
    for p in policies:
        if p['id'] != approved['policy']:
            turned_down(found, p, 'policy', 'superseded by a later policy')
    for c in seen(v, 'chat'):
        if c['id'] == approved['instruction']:
            continue
        if c['link'] == task['id'] and c['writer'] != policy['vp']:
            turned_down(found, c, 'chat', 'chat not by the policy VP')
        elif c['writer'] == policy['vp'] and c['link'] != task['id']:
            turned_down(found, c, 'chat', 'chat linked to another task')
        elif c['writer'] == policy['vp']:
            turned_down(found, c, 'chat', 'superseded by a later instruction')
    if price is None:
        return found
    for s in seen(v, 'signoffs'):
        if s['id'] in (approved['vp'], approved['finance']):
            continue
        if s['by'] not in (policy['vp'], policy['finance']):
            reason = 'sign-off by someone who is not the policy officer'
        elif s['quote'] != price['quote']:
            reason = 'sign-off on another quote'
        else:
            reason = 'superseded by a later sign-off by the same officer'
        turned_down(found, s, 'signoffs', reason)
    return found


def followup_rejects(v: View, task: Record, terms: Dict[str, Any], follow: Dict[str, Any]) -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    for h in seen(v, 'handoffs'):
        if h['task'] != task['id'] or h['id'] == follow['handoff']:
            continue
        reason = 'handoff only %s' % h['status'] if h['status'] != 'accepted' else 'superseded by a later accepted handoff'
        turned_down(found, h, 'handoffs', reason)
    prefix = 'HOLD %s / ' % terms['lot']
    emails: Dict[str, List[str]] = {}

    def email(who: str) -> List[str]:
        if who not in emails:
            person = v.store.staff(v.org, who)
            emails[who] = addresses(person['email']) if person else []
        return emails[who]

    for m in seen(v, 'mail'):
        if m['id'] == follow['receipt']:
            continue
        to_desk = terms['desk'] in addresses(m['to'])
        if not to_desk and not m['body'].lstrip().upper().startswith('HOLD'):
            continue
        if m['delivery'] != 'delivered':
            reason = 'hold mail not delivered (%s)' % m['delivery']
        elif not to_desk:
            reason = 'wrong desk'
        elif m['at_s'] < task['at_s']:
            reason = 'before task creation'
        elif m['at_s'] >= terms['cutoff']:
            reason = 'after the cut-off'
        elif not m['body'].startswith(prefix):
            reason = 'body does not start with `%s`' % prefix
        elif not set(addresses(m['sender'])) & set(email(owner_at(v, task, m['at_s'])) + email(v.viewer)):
            reason = 'sender was not the owner then or the lead'
        else:
            reason = 'not the first qualifying delivery'
        turned_down(found, m, 'mail', reason)
    return found


def next_rejects(v: View, task: Record, action: Dict[str, Any]) -> List[Dict[str, str]]:
    return [{'id': r['id'], 'table': 'reminders', 'reason': 'older than the latest reminder row'}
            for r in seen(v, 'reminders') if r['task'] == task['id'] and r['id'] != action['ledger']]


def reason_for(v: View, terms: Dict[str, Any], price: Dict[str, Any], claimed: int) -> Optional[str]:
    """Which known slip turns the real rate into the claimed one, within the same-rate tolerance."""
    doc = next(d for d in seen(v, 'documents') if d['id'] == price['quote'])
    fleet = yearly(doc['text'], 'fleet', doc['id'])
    options = [(fleet - terms['current'], terms['current'], 'leaves out the mandatory Dispatch line'),
               (price['annual'] - terms['original'], terms['original'], "ignores the signed riders already in today's charge"),
               (price['year_one'] - terms['current'], terms['current'], 'includes the one-time mobilisation')]
    return next((text for top, base, text in options if base and abs(round(10000 * top / base) - claimed) <= SAME_WITHIN_BPS), None)


def claims_of(v: View, terms: Dict[str, Any], price: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Every percentage written in a visible mail or chat, set against the computed rate."""
    rows = [(m, 'mail', m['body'], m['sender']) for m in seen(v, 'mail')] + [(c, 'chat', c['text'], c['writer']) for c in seen(v, 'chat')]
    found = []
    for row, table, text, by in sorted(rows, key=lambda r: (r[0]['at_s'], r[0]['_n'])):
        for number in PERCENT.findall(text):
            claimed = round(float(number) * 100)
            bps = price and price['bps']
            gap = None if bps is None else claimed - bps
            relation = None if gap is None else 'same' if abs(gap) <= SAME_WITHIN_BPS else 'lower' if gap < 0 else 'higher'
            supplier = table == 'mail' and row['delivery'] == 'received' and terms['sender'] in addresses(by)
            reason = reason_for(v, terms, price, claimed) if supplier and price and relation != 'same' else None
            found.append({'id': row['id'], 'table': table, 'by': by, 'from_supplier': supplier, 'percent': float(number), 'computed_percent': None if bps is None else bps / 100,
                          'relation': relation, 'reason': reason})
    return found


def explain(store: Store, question: Record) -> Explained:
    """The five graded groups of `answer`, plus support IDs and turned-down candidates per group and the price claims."""
    out: Explained = dict(answer(store, question), support={g: [] for g in GROUPS}, rejected={g: [] for g in GROUPS}, claims=[])
    if out['agreement'] is None:
        return out
    task = store.task(question['org'], question['task'])
    v = View(store, question['org'], task['room'], question['viewer'], question['at_s'])
    terms = contract(v, task)
    price = quote(v, terms)
    approved = approval(v, task, terms, price)
    follow = followup(v, task, terms)
    support, rejected = out['support'], out['rejected']
    support['agreement'] = [terms['source']] + terms['riders']
    rejected['agreement'] = agreement_rejects(v, terms)
    if price:
        support['price'] = [price['quote'], price['letter']]
    rejected['price'] = price_rejects(v, terms, price)
    support['approval'] = [approved[k] for k in ('policy', 'vp', 'finance', 'instruction') if approved[k]]
    rejected['approval'] = approval_rejects(v, task, price, approved)
    out['claims'] = claims_of(v, terms, price)
    if follow is None:
        return out
    support['followup'] = [task['id']] + [follow[k] for k in ('handoff', 'receipt') if follow[k]]
    rejected['followup'] = followup_rejects(v, task, terms, follow)
    action = out['next']
    ids = [action['ledger']]
    if action['action'] == 'closed':
        ids.append(follow['receipt'])
    elif action['action'] == 'pause_contact':
        ids.append(approved['instruction'])
    elif action['action'] == 'review_price':
        ids += [approved['vp'], approved['finance']]
    support['next'] = [i for i in ids if i]
    rejected['next'] = next_rejects(v, task, action)
    return out
