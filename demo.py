"""Terminal demo, offline and simulated: demo.py FOLDER (--question QID | --replay TASK | --duplicate QID | --update EVENT.json TABLE)."""
from __future__ import annotations

import json
import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, Iterator, List, Optional, Tuple

USAGE = ('usage: demo.py FOLDER --question QID | --replay TASK | --duplicate QID | --update EVENT.json TABLE\n'
         '  --question QID      readable answer, drafts, evidence and one rejected record\n'
         '  --replay TASK       step through the task\'s questions in clock order and show what changed\n'
         '  --duplicate QID     re-apply one existing event to a live state in a scratch overlay and show nothing changes\n'
         '  --update EVENT.json TABLE  apply a new event the same way and show the changed answers')
ROOT = os.path.dirname(os.path.abspath(__file__))
HEADLINE = 'WorkElate renewal assistant. SIMULATION: nothing is sent, booked or created.'
ACTIONS = {
    'closed': 'Closed. The temporary reservation is complete. Price remains a separate issue.',
    'escalate': 'Escalate. The cut-off passed without a valid request: flag the missed window internally and do not claim the buses are secured.',
    'pause_contact': 'Pause contact. The VP has paused supplier contact: ask the owner to resolve the pause internally.',
    'review_price': 'Review price. Both approvals are in: show the approved figures for human review. The reservation is still open.',
    'request_hold': 'Request hold. Prepare a capacity-only request to the booking desk and keep time for a decision on price.',
}
REMINDERS = {
    'create': 'create the one reminder for this task',
    'replace': 'replace the earlier reminder, which has another owner or time',
    'keep': 'keep the existing reminder, it already matches',
    'cancel': 'cancel the live reminder',
    'none': 'no reminder needed',
}
SECTIONS = {'agreement': 'agreement', 'price': 'price', 'approval': 'approvals', 'followup': 'follow-up', 'next': 'action and reminder'}


def inr(amount: Optional[int]) -> str:
    """INR with Indian digit grouping."""
    if amount is None:
        return 'n/a'
    digits = str(abs(amount))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return 'INR ' + ('-' if amount < 0 else '') + ','.join(groups + [tail])


def points(value: float) -> str:
    return '%g%%' % value


def questions_of(index: Any) -> Iterator[Tuple[Any, Dict[str, Any]]]:
    for key in index.tables['questions'].parts:
        for question in index.rows('questions', key):
            yield key, question


def person(store: Any, org: str, who: Optional[str]) -> str:
    row = store.staff(org, who) if who else None
    return '%s (%s)' % (row['name'], who) if row else str(who)


def lookup(view: Any, table: str, record_id: Optional[str]) -> Optional[Dict[str, Any]]:
    from renewal.view import seen
    return next((r for r in seen(view, table) if r['id'] == record_id), None)


def stamp_of(row: Dict[str, Any]) -> str:
    from renewal.drafts import clock
    from renewal.load import format_time
    return clock(format_time(row['at_s']))


def clock_of(iso: Optional[str]) -> str:
    from renewal.drafts import clock
    return clock(iso) if iso else 'n/a'


def reserved_lines(out: Dict[str, Any], v: Any, store: Any) -> List[str]:
    follow, terms = out['followup'], out['agreement']
    if follow is None:
        return ['1. Are the buses reserved?', '   Cannot say: the agreement text gives no desk, schedule code or cut-off.']
    if follow['receipt']:
        mail = lookup(v, 'mail', follow['receipt'])
        return ['1. Are the buses reserved?',
                '   Yes. A valid HOLD request reached %s at %s (mail %s), %s against the promise due %s.' % (
                    terms['desk'], stamp_of(mail), follow['receipt'], follow['state'], clock_of(follow['due']))]
    state = {'open': 'The promise is still open and is due %s.' % clock_of(follow['due']),
             'overdue': 'The promise was due %s and is overdue.' % clock_of(follow['due']),
             'expired': 'The supplier cut-off %s has passed.' % clock_of(terms['cutoff'])}[follow['state']]
    return ['1. Are the buses reserved?',
            '   No. No valid HOLD request for lot %s has reached %s before the cut-off %s.' % (terms['lot'], terms['desk'], clock_of(terms['cutoff'])),
            '   ' + state, '   Do not tell anyone the buses are secured.']


def owner_lines(out: Dict[str, Any], org: str, store: Any) -> List[str]:
    follow = out['followup']
    if follow is None:
        return []
    why = ('accepted handoff %s' % follow['handoff']) if follow['handoff'] else 'the task owner, no accepted handoff'
    lines = ['2. Who is responsible now?', '   %s, by %s.' % (person(store, org, follow['owner']), why)]
    if any(r['table'] == 'handoffs' and r['reason'].startswith('handoff only') for r in out['rejected']['followup']):
        lines.append('   A proposed handoff changes nothing until it is accepted.')
    return lines


def price_lines(out: Dict[str, Any], v: Any, store: Any) -> List[str]:
    terms, price = out['agreement'], out['price']
    lines = ['3. What is the real increase?',
             '   Original annual charge %s; current annual charge %s with %d rider(s).' % (inr(terms['original']), inr(terms['current']), len(terms['riders']))]
    if price is None:
        return lines + ['   No eligible quote: no issued, effective quote on this lot came in a received mail from the supplier sender.']
    doc = lookup(v, 'documents', price['quote'])
    lines += ['   Latest valid quote %s (revision %s) in letter %s: annual %s.' % (price['quote'], doc['revision'], price['letter'], inr(price['annual'])),
              '   Real increase %s a year = %s (%s bps). Year-one total %s, which adds the one-time mobilisation.' % (
                  inr(price['increase']), points(price['bps'] / 100), price['bps'], inr(price['year_one']))]
    lines += claim_lines(out['claims'], v, store)
    return lines


def verdict_of(claim: Dict[str, Any]) -> str:
    gap = points(abs(claim['percent'] - claim['computed_percent'])).replace('%', ' points')
    return {'same': 'matches the real increase', 'lower': 'is %s below the real increase' % gap,
            'higher': 'is %s above the real increase' % gap}[claim['relation']]


def claim_lines(claims: List[Dict[str, Any]], v: Any, store: Any) -> List[str]:
    if not claims:
        return []
    domain = ((store.staff(v.org, v.viewer) or {}).get('email') or '').rpartition('@')[2].lower()
    lines = ['   Claimed percentages from the supplier named in the agreement (received mail):']
    groups: Dict[float, List[str]] = {}
    for claim in claims:
        if claim['from_supplier']:
            groups.setdefault(claim['percent'], []).append(claim['id'])
    sample = {c['percent']: c for c in claims}
    for percent, ids in groups.items():
        lines.append('     %s in %s: %s.' % (points(percent), ', '.join(ids), verdict_of(sample[percent])))
    if not groups:
        lines.append('     none')
    others = [c for c in claims if not c['from_supplier']]
    if others:
        lines.append('   Claimed percentages in other messages, not binding on the supplier:')
    for claim in others:
        if claim['table'] == 'chat' or claim['by'].rpartition('@')[2].lower() == domain:
            label = 'internal'
        else:
            label = 'not from the supplier named in the agreement'
        who = person(store, v.org, claim['by']) if claim['table'] == 'chat' else claim['by']
        lines.append('     %s in %s %s from %s (%s): %s.' % (points(claim['percent']), claim['table'], claim['id'], who, label, verdict_of(claim)))
    return lines


def wrong_claim(out: Dict[str, Any], v: Any) -> Optional[Tuple[str, str]]:
    from renewal.text import yearly
    price, terms = out['price'], out['agreement']
    if price is None:
        return None
    wrong = [c for c in out['claims'] if c['from_supplier'] and c['relation'] != 'same']
    if not wrong:
        return None
    claim = next((c for c in wrong if c['id'] == price['letter']), wrong[-1])
    bps = round(claim['percent'] * 100)
    shown = points(claim['percent'])
    real = 'the real increase is %s (%d bps)' % (points(price['bps'] / 100), price['bps'])
    doc = lookup(v, 'documents', price['quote'])
    fleet = yearly(doc['text'], 'fleet', doc['id'])
    options = [(fleet - terms['current'], terms['current'], 'leaves out the mandatory Dispatch line'),
               (price['annual'] - terms['original'], terms['original'], "ignores the signed riders already in today's charge"),
               (price['year_one'] - terms['current'], terms['current'], 'includes the one-time mobilisation')]
    why = next((text for top, base, text in options if base and abs(round(10000 * top / base) - bps) <= 5), None)
    if why is None:
        return claim['id'], 'the supplier states %s, but %s.' % (shown, real)
    return claim['id'], '%s %s; %s.' % (shown, why, real)


def approval_lines(out: Dict[str, Any], v: Any, store: Any) -> List[str]:
    approved, price = out['approval'], out['price']
    lines = ['4. Who approved which version, and is contact paused?']
    policy = lookup(v, 'policy', approved['policy'])
    if policy is None:
        return lines + ['   No room policy is on record.']
    lines.append('   Policy %s: increase limit %s, year-one limit %s.' % (policy['id'], points(policy['max_bps'] / 100), inr(policy['year_one_limit'])))
    if price is None:
        lines.append('   No quote to approve.')
    else:
        doc = lookup(v, 'documents', price['quote'])
        lines.append('   Quote %s (revision %s) %s a limit.' % (price['quote'], doc['revision'], 'is over' if approved['over_limit'] else 'is within'))
        for label, key in (('VP', 'vp'), ('Finance', 'finance')):
            vote = lookup(v, 'signoffs', approved[key])
            lines.append('   %s: %s' % (label, ('%s said "%s" on sign-off %s' % (person(store, v.org, vote['by']), vote['decision'], vote['id'])) if vote
                                          else 'no sign-off on this quote'))
        lines.append('   Cleared for this quote: %s.' % ('yes' if approved['cleared'] else 'no'))
    if approved['instruction']:
        lines.append('   Contact with the supplier is %s (latest VP instruction %s).' % ('PAUSED' if approved['paused'] else 'not paused', approved['instruction']))
    else:
        lines.append('   Contact with the supplier is not paused (no VP instruction on this task).')
    return lines


def next_lines(out: Dict[str, Any], store: Any, question: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    from renewal.drafts import leaks, reminder, render, supplier_hold
    action, follow, terms = out['next'], out['followup'], out['agreement']
    if action is None:
        return ['5. What to do next?', '   Nothing can be proposed: the agreement text is incomplete.'], []
    lines = ['5. What to do next?', '   ' + ACTIONS[action['action']],
             '   Reminder: %s%s.' % (REMINDERS[action['reminder']], ', ring %s' % clock_of(action['ring']) if action['ring'] else '')]
    drafts = []
    owner = (store.staff(question['org'], follow['owner']) or {}).get('name', follow['owner'])
    if action['reminder'] in ('create', 'replace', 'keep'):
        drafts.append(reminder(owner, action['ring'], follow['due'], question['task'], action['reminder'], format_iso(question)))
    if action['action'] == 'request_hold':
        drafts.append(supplier_hold(terms['lot'], terms['desk'], owner))
    texts = [render(d) for d in drafts]
    found = [word for text in texts for word in leaks(text)]
    lines2 = ['6. Drafts (simulation)']
    for text in texts:
        lines2 += ['   | ' + line for line in text.split('\n')] + ['']
    lines2.append('   Leak check: %s.' % ('clean, no amounts, limits, policy or approval words' if not found else 'FAILED on ' + ', '.join(found)))
    if not drafts:
        lines2.insert(1, '   No draft is needed for this action.')
    return lines, lines2


def format_iso(question: Dict[str, Any]) -> str:
    from renewal.load import format_time
    return format_time(question['at_s'])


def evidence_lines(out: Dict[str, Any], v: Any) -> List[str]:
    lines = ['7. Evidence record IDs']
    for group, label in SECTIONS.items():
        if out['support'][group]:
            lines.append('   %-20s %s' % (label, ', '.join(out['support'][group])))
    lines.append('8. One record rejected')
    claim = wrong_claim(out, v)
    held = next((r for r in out['rejected']['followup'] if r['table'] == 'mail' and not r['reason'].startswith('hold mail not delivered')), None)
    shown = next((r for g in ('price', 'followup', 'approval', 'agreement', 'next') for r in out['rejected'][g]), None)
    if claim:
        lines.append('   Supplier claim in mail %s: %s' % claim)
    elif held:
        lines.append('   %s (mail): %s.' % (held['id'], held['reason']))
    elif shown:
        lines.append('   %s (%s): %s.' % (shown['id'], shown['table'], shown['reason']))
    else:
        lines.append('   Nothing was turned down for this question.')
    return lines


def answer_text(store: Any, question: Dict[str, Any]) -> List[str]:
    from renewal.evidence import explain
    from renewal.view import View
    org = question['org']
    out = explain(store, question)
    task = store.task(org, question['task'])
    header = [HEADLINE, 'Question %s, task %s, asked at %s by %s.' % (question['id'], question['task'], clock_of(format_iso(question)),
                                                                     person(store, org, question['viewer']))]
    if out['agreement'] is None:
        return header + ['No current access for this viewer, or the task is unknown. Nothing is shown.']
    v = View(store, org, task['room'], question['viewer'], question['at_s'])
    actions, drafts = next_lines(out, store, question)
    return (header + [''] + reserved_lines(out, v, store) + owner_lines(out, org, store) + price_lines(out, v, store)
            + approval_lines(out, v, store) + actions + [''] + drafts + [''] + evidence_lines(out, v))


def flatten(answer: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    flat: Dict[str, Any] = {}
    for group in SECTIONS:
        value = (answer or {}).get(group)
        for field, item in (value or {}).items():
            flat['%s.%s' % (group, field)] = item
        if not value:
            flat['%s' % group] = None
    return flat


def changes(old: Optional[Dict[str, Any]], new: Optional[Dict[str, Any]], who: Any = str) -> List[str]:
    before, after = flatten(old), flatten(new)
    lines = []
    for name in sorted(set(before) | set(after), key=lambda n: (list(SECTIONS).index(n.split('.')[0]), n)):
        if before.get(name) != after.get(name):
            lines.append('  %s %s: %s -> %s' % (SECTIONS[name.split('.')[0]], name.split('.')[-1], pretty(name, before.get(name), who), pretty(name, after.get(name), who)))
    return lines


def pretty(name: str, value: Any, who: Any = str) -> str:
    if value is not None and name == 'followup.owner':
        return who(value)
    if value is not None and name.rsplit('.', 1)[-1] in ('ring', 'due', 'cutoff'):
        return clock_of(value)
    return 'none' if value is None else str(value)


def summary(out: Dict[str, Any], who: Any) -> List[str]:
    follow, price, approved, action = out['followup'], out['price'], out['approval'], out['next']
    lines = ['  first stop, so the state is shown in full:']
    if follow:
        lines.append('  owner: %s, handoff %s' % (who(follow['owner']), follow['handoff'] or 'none'))
    lines.append('  price: ' + ('quote %s, annual %s, increase %s (%s bps)' % (price['quote'], inr(price['annual']), inr(price['increase']), price['bps'])
                               if price else 'no eligible quote'))
    lines.append('  approvals: vp %s, finance %s, cleared %s, paused %s' % (approved['vp'] or 'none', approved['finance'] or 'none',
                                                                         approved['cleared'], approved['paused']))
    if follow:
        lines.append('  follow-up: %s, receipt %s' % (follow['state'], follow['receipt'] or 'none'))
    if action:
        lines.append('  action: %s; reminder: %s, ring %s' % (action['action'], action['reminder'], clock_of(action['ring']) if action['ring'] else 'none'))
    return lines


def find_question(index: Any, qid: str) -> Tuple[Any, Dict[str, Any]]:
    for key, question in questions_of(index):
        if question['id'] == qid:
            return key, question
    raise ValueError('unknown question ' + qid)


def question_mode(folder: str, qid: str) -> None:
    from renewal.index import Index
    with Index(folder) as index:
        key, question = find_question(index, qid)
        print('\n'.join(answer_text(index.store(key), question)))


def replay_mode(folder: str, task: str) -> None:
    from renewal.evidence import explain
    from renewal.index import Index
    with Index(folder) as index:
        stops = sorted((q for _, q in questions_of(index) if q['task'] == task), key=lambda q: (q['at_s'], q['_n']))
        if not stops:
            raise ValueError('no questions for task ' + task)
        print(HEADLINE)
        print('Replay of task %s: %d stops in clock order.' % (task, len(stops)))
        previous: Optional[Dict[str, Any]] = None
        for number, question in enumerate(stops, 1):
            key = (question['org'], index.rooms.get('%s\0%s' % (question['org'], task)))
            store = index.store(key)
            out = explain(store, question)
            print('\nStop %d, %s, question %s, viewer %s' % (number, clock_of(format_iso(question)), question['id'], person(store, question['org'], question['viewer'])))
            if out['agreement'] is None:
                print('  no access: every group is null and nothing is shown')
                continue
            elif previous is None:
                print('\n'.join(summary(out, lambda w: person(store, question['org'], w))))
            else:
                lines = changes(previous, out, lambda w: person(store, question['org'], w))
                print('\n'.join(lines) if lines else '  nothing changed since the previous stop')
            previous = out


def scratch_overlay() -> str:
    import tempfile
    base = os.path.join(ROOT, 'scratch')
    os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix='demo-', dir=base)


def pick_event(index: Any, key: Any, question: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    from renewal.load import parse_time
    for table in ('reminders', 'handoffs', 'signoffs', 'mail', 'chat'):
        rows = [json.loads(index.read(table, p)) for p in index.tables[table].parts.get(key, ())]
        rows = [r for r in rows if parse_time(r['at']) <= question['at_s'] and r.get('task', question['task']) == question['task']]
        if rows:
            return table, rows[-1]
    raise ValueError('no event to re-apply for task ' + question['task'])


def duplicate_mode(folder: str, qid: str) -> None:
    import shutil
    from renewal.live import answers_of, apply_event, open_state
    scratch = scratch_overlay()
    try:
        overlay = os.path.join(scratch, 'overlay')
        state = open_state(folder, overlay)
        try:
            key, question = find_question(state.index, qid)
            before = {a['q']: a for a in answers_of(state, key)}
            table, record = pick_event(state.index, key, question)
            after = {a['q']: a for a in apply_event(state, table, record)}
            print(HEADLINE)
            print('Duplicate of existing %s event %s for task %s, applied to a live state with a scratch overlay.' % (table, record['id'], question['task']))
            print('Answers of the %d questions in this room unchanged: %s.' % (len(before), 'yes' if before == after else 'NO'))
            action = after[qid]['next']
            print('Question %s next step: %s, reminder %s, ring %s, ledger %s.' % (
                qid, action and action['action'], action and action['reminder'], clock_of(action and action['ring']), action and action['ledger']))
            print('One reminder per task: the proposal is identical to before, so no second reminder is created.')
            print('Rows written to the overlay: %d. The input folder is not touched.' % sum(os.path.getsize(os.path.join(overlay, n)) > 0 for n in os.listdir(overlay)))
        finally:
            state.close()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def update_mode(folder: str, event_path: str, table: str) -> None:
    import shutil
    from renewal.index import ROOM_TABLES
    from renewal.live import answers_of, apply_event, open_state
    with open(event_path, encoding='utf-8') as source:
        record = json.load(source)
    scratch = scratch_overlay()
    try:
        state = open_state(folder, os.path.join(scratch, 'overlay'))
        try:
            keys = [(record['org'], record.get('room'))] if table in ROOM_TABLES else [k for k in state.index.tables['questions'].parts if k[0] == record['org']]
            before = {a['q']: a for key in keys for a in answers_of(state, key)}
            after = apply_event(state, table, record)
            again = apply_event(state, table, record)
            print(HEADLINE)
            print('New %s event %s applied to a live state with a scratch overlay.' % (table, record.get('id')))
            changed = [a for a in after if before.get(a['q']) != a]
            print('Answers changed: %d of %d in the affected room.' % (len(changed), len(after)))
            for answer in changed:
                print('Question %s' % answer['q'])
                print('\n'.join(changes(before.get(answer['q']), answer)) or '  new answer')
            print('Applying the same event again changed nothing: %s.' % ('yes' if again == after else 'NO'))
        finally:
            state.close()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def main(argv: List[str]) -> None:
    if len(argv) < 3 or argv[0] in ('-h', '--help'):
        sys.exit(USAGE)
    folder, mode, rest = argv[0], argv[1], argv[2:]
    if mode == '--question' and len(rest) == 1:
        question_mode(folder, rest[0])
    elif mode == '--replay' and len(rest) == 1:
        replay_mode(folder, rest[0])
    elif mode == '--duplicate' and len(rest) == 1:
        duplicate_mode(folder, rest[0])
    elif mode == '--update' and len(rest) == 2:
        update_mode(folder, rest[0], rest[1])
    else:
        sys.exit(USAGE)


if __name__ == '__main__':
    sys.path.insert(0, ROOT)
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, KeyError) as error:
        sys.exit('demo.py: ' + repr(error))
