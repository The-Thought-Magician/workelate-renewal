import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests' / 'python'))

from renewal.drafts import MARK, leaks, reminder, render, supplier_hold  # noqa: E402
from renewal.engine import GROUPS, run  # noqa: E402
from renewal.evidence import explain  # noqa: E402
from renewal.index import Index  # noqa: E402
from test_engine import fixture, hold  # noqa: E402

DATA = ROOT / 'challenge' / 'data'
PILOT = DATA / '1000' / 'renewal'
PILOT_QUESTION = 'x29e267e6f08b'
FOLDERS = [DATA / '1000' / 'renewal', DATA / '10000' / 'renewal'] + sorted(p for p in (ROOT / 'tests' / 'python' / 'blind').glob('*/*') if p.is_dir())
QUOTE_TEXT = 'Fleet | INR 1,10,000 | month\nDispatch | INR 0 | month\nMobilisation | INR 0 | once'


def explained(folder: Path) -> list:
    with Index(folder) as index:
        return [explain(index.store(key), q) for key in index.tables['questions'].parts for q in index.rows('questions', key)]


def by_q(rows: list) -> dict:
    return {row['q']: row for row in rows}


def quote_doc(did: str, **fields: object) -> dict:
    base = {'id': did, 'org': 'O', 'room': 'R', 'at': '2026-12-12T00:00+05:30', 'kind': 'quotation', 'status': 'issued',
            'effective': '2026-12-12T00:00+05:30', 'parent': 'src', 'lot': 'LT-1', 'revision': 1, 'access_ends': None, 'text': QUOTE_TEXT}
    return dict(base, **fields)


def letter(mid: str, files: list, sender: str = 's@sup.example', delivery: str = 'received', body: str = 'Offer attached.') -> dict:
    return {'id': mid, 'org': 'O', 'room': 'R', 'at': '2026-12-12T01:00+05:30', 'sender': sender, 'to': 'lead@x.example', 'body': body,
            'delivery': delivery, 'files': files}


def explain_fixture(extra: dict, question_at: str = '2026-12-14T16:00+05:30') -> dict:
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests' / 'python')) as folder:
        fixture(Path(folder), extra, question_at)
        return explained(Path(folder))[0]


def reasons(out: dict, group: str) -> dict:
    return {r['id']: r['reason'] for r in out['rejected'][group]}


class SameAsRunTests(unittest.TestCase):
    def test_five_groups_equal_run_on_every_folder(self) -> None:
        for folder in FOLDERS:
            answers, _ = run(folder)
            got = explained(folder)
            self.assertEqual(len(got), len(answers), folder)
            for answer, out in zip(sorted(answers, key=lambda a: a['q']), sorted(got, key=lambda o: o['q'])):
                self.assertEqual({k: out[k] for k in ['q'] + GROUPS}, answer, '%s %s' % (folder, answer['q']))


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.out = by_q(explained(PILOT))[PILOT_QUESTION]
        cls.answer = by_q(run(PILOT)[0])[PILOT_QUESTION]

    def test_support_ids_are_the_engine_values(self) -> None:
        a, support = self.answer, self.out['support']
        self.assertEqual(support['agreement'], [a['agreement']['source']] + a['agreement']['riders'])
        self.assertEqual(support['price'], [a['price']['quote'], a['price']['letter']])
        self.assertEqual(support['approval'], [a['approval'][k] for k in ('policy', 'vp', 'finance', 'instruction')])
        self.assertEqual(support['followup'], [self.out_task()])
        self.assertEqual(support['next'], [a['next']['ledger']])

    def out_task(self) -> str:
        return json.loads(next(line for line in (PILOT / 'questions.jsonl').read_text().splitlines() if PILOT_QUESTION in line))['task']

    def test_every_claim_is_set_against_the_computed_rate(self) -> None:
        bps = self.answer['price']['bps']
        self.assertTrue(self.out['claims'])
        for claim in self.out['claims']:
            self.assertEqual(claim['computed_percent'], bps / 100)
            gap = round(claim['percent'] * 100) - bps
            self.assertEqual(claim['relation'], 'same' if abs(gap) <= 5 else 'lower' if gap < 0 else 'higher')

    def test_rejected_records_are_never_support_and_have_reasons(self) -> None:
        for group in GROUPS:
            settled = set(self.out['support'][group])
            for row in self.out['rejected'][group]:
                self.assertEqual(set(row), {'id', 'table', 'reason'})
                self.assertTrue(row['reason'])
                if row['table'] != 'mail' or group != 'price':
                    self.assertNotIn(row['id'], settled)

    def test_supplier_claim_carries_its_reason(self) -> None:
        eight = [c for c in self.out['claims'] if c['from_supplier'] and c['percent'] == 8.0]
        self.assertTrue(eight)
        for claim in eight:
            self.assertEqual(claim['reason'], 'leaves out the mandatory Dispatch line')
        for claim in self.out['claims']:
            self.assertIn('reason', claim)

    def test_claims_carry_from_supplier(self) -> None:
        sender = json.loads(next(line for line in (PILOT / 'documents.jsonl').read_text().splitlines()
                                 if self.answer['agreement']['source'] in line))['text']
        self.assertIn('@', sender)
        mails = {json.loads(line)['id']: json.loads(line) for line in (PILOT / 'mail.jsonl').read_text().splitlines()}
        for claim in self.out['claims']:
            self.assertIsInstance(claim['from_supplier'], bool)
            if claim['from_supplier']:
                self.assertEqual(mails[claim['id']]['delivery'], 'received')
        self.assertTrue(any(c['from_supplier'] for c in self.out['claims']))
        self.assertTrue(any(not c['from_supplier'] for c in self.out['claims']))

    def test_pilot_rejections_name_the_failed_rule(self) -> None:
        text = ' | '.join(r['reason'] for g in GROUPS for r in self.out['rejected'][g])
        for phrase in ('quote not issued', 'other lot', 'rider draft', 'handoff only proposed', 'wrong desk', 'not delivered'):
            self.assertIn(phrase, text)


class ReasonTests(unittest.TestCase):
    def test_no_access_gives_nulls_and_no_evidence(self) -> None:
        out = explain_fixture({'access': [{'id': 'a2', 'org': 'O', 'room': 'R', 'at': '2026-12-02T00:00+05:30', 'viewer': 'lead', 'state': 'revoke'}]})
        self.assertTrue(all(out[g] is None for g in GROUPS))
        self.assertEqual(out['claims'], [])
        self.assertTrue(all(out['support'][g] == [] and out['rejected'][g] == [] for g in GROUPS))

    def test_quote_reasons(self) -> None:
        docs = [quote_doc('good', revision=2), quote_doc('old', revision=1), quote_doc('draft', status='draft'), quote_doc('lot', lot='ZZ-9'),
                quote_doc('par', parent='other'), quote_doc('later', effective='2026-12-15T00:00+05:30'),
                quote_doc('ended', access_ends='2026-12-14T15:00+05:30'), quote_doc('loose')]
        mails = [letter('m1', ['good', 'old']), letter('m2', ['good'], delivery='bounced'), letter('m3', ['good'], sender='x@other.example')]
        out = explain_fixture({'documents': docs, 'mail': mails})
        self.assertEqual(out['support']['price'], ['good', 'm1'])
        got = reasons(out, 'price')
        self.assertEqual(got['draft'], 'quote not issued')
        self.assertEqual(got['lot'], 'other lot')
        self.assertEqual(got['par'], 'other parent')
        self.assertIn('effective later', got['later'])
        self.assertIn('blocked at access_ends', got['ended'])
        self.assertIn('not attached to a received mail', got['loose'])
        self.assertIn('lower revision', got['old'])
        self.assertIn('not a received mail', got['m2'])
        self.assertIn('not a received mail', got['m3'])

    def test_older_letter_for_the_same_revision(self) -> None:
        later = dict(letter('m2', ['good']), at='2026-12-12T02:00+05:30')
        out = explain_fixture({'documents': [quote_doc('good')], 'mail': [letter('m1', ['good']), later]})
        self.assertEqual(out['support']['price'], ['good', 'm2'])
        self.assertEqual(reasons(out, 'price')['m1'], 'older letter for the same revision')

    def test_hold_mail_reasons(self) -> None:
        mails = [hold('ok', '2026-12-14T14:00+05:30'), hold('again', '2026-12-14T14:30+05:30'),
                 hold('draft', '2026-12-14T13:00+05:30', delivery='draft'),
                 hold('late', '2026-12-14T17:30+05:30'), hold('early', '2026-12-10T00:00+05:30'),
                 hold('body', '2026-12-14T13:00+05:30', body='Hold LT-1 / x'),
                 hold('who', '2026-12-14T13:00+05:30', sender='stranger@x.example'),
                 dict(hold('desk', '2026-12-14T13:00+05:30'), to='other@sup.example')]
        out = explain_fixture({'mail': mails}, question_at='2026-12-14T18:00+05:30')
        self.assertEqual(out['followup']['receipt'], 'ok')
        got = reasons(out, 'followup')
        self.assertNotIn('ok', got)
        self.assertEqual(got['again'], 'not the first qualifying delivery')
        self.assertIn('not delivered', got['draft'])
        self.assertEqual(got['late'], 'after the cut-off')
        self.assertEqual(got['early'], 'before task creation')
        self.assertIn('does not start with `HOLD LT-1 / `', got['body'])
        self.assertEqual(got['who'], 'sender was not the owner then or the lead')
        self.assertEqual(got['desk'], 'wrong desk')
        self.assertEqual(out['support']['followup'], ['t', 'ok'])
        self.assertEqual(out['support']['next'], ['ok'])

    def test_rider_reasons(self) -> None:
        def rider(rid: str, at: str, **fields: object) -> dict:
            return dict({'id': rid, 'org': 'O', 'room': 'R', 'at': at, 'kind': 'amendment', 'status': 'signed', 'effective': at, 'parent': 'src',
                         'series': 's1', 'text': 'Standby | INR 1,000 | month'}, **fields)
        docs = [rider('r1', '2026-09-01T00:00+05:30'), rider('r2', '2026-10-01T00:00+05:30'), rider('d', '2026-10-02T00:00+05:30', status='draft'),
                rider('fut', '2026-10-03T00:00+05:30', effective='2027-01-01T00:00+05:30'), rider('oth', '2026-10-04T00:00+05:30', parent='zzz')]
        out = explain_fixture({'documents': docs})
        self.assertEqual(out['agreement']['riders'], ['r2'])
        self.assertEqual(out['support']['agreement'], ['src', 'r2'])
        got = reasons(out, 'agreement')
        self.assertEqual(got['r1'], 'superseded in its series by r2')
        self.assertEqual(got['d'], 'rider draft, not signed')
        self.assertIn('not yet in effect', got['fut'])
        self.assertEqual(got['oth'], 'other parent')

    def test_approval_reasons_and_claims(self) -> None:
        policy = {'id': 'p2', 'org': 'O', 'room': 'R', 'at': '2026-12-10T00:00+05:30', 'vp': 'vp', 'finance': 'fin', 'max_bps': 500, 'year_one_limit': 99999999}
        extra = {
            'documents': [quote_doc('good')], 'mail': [letter('m1', ['good'], body='This is a 3% rise, honest.')],
            'policy': [dict(policy, id='p1', at='2026-12-01T00:00+05:30'), policy],
            'signoffs': [{'id': 's1', 'org': 'O', 'room': 'R', 'at': '2026-12-13T00:00+05:30', 'quote': 'good', 'by': 'fin', 'decision': 'cleared'},
                         {'id': 's2', 'org': 'O', 'room': 'R', 'at': '2026-12-13T01:00+05:30', 'quote': 'good', 'by': 'fin', 'decision': 'cleared'},
                         {'id': 's3', 'org': 'O', 'room': 'R', 'at': '2026-12-13T01:00+05:30', 'quote': 'other', 'by': 'vp', 'decision': 'approved'},
                         {'id': 's4', 'org': 'O', 'room': 'R', 'at': '2026-12-13T01:00+05:30', 'quote': 'good', 'by': 'nobody', 'decision': 'approved'}],
            'chat': [{'id': 'c1', 'org': 'O', 'room': 'R', 'at': '2026-12-13T01:00+05:30', 'writer': 'vp', 'text': 'First', 'link': 't'},
                     {'id': 'c2', 'org': 'O', 'room': 'R', 'at': '2026-12-13T02:00+05:30', 'writer': 'vp', 'text': 'Second', 'link': 't'},
                     {'id': 'c3', 'org': 'O', 'room': 'R', 'at': '2026-12-13T02:00+05:30', 'writer': 'other', 'text': 'Cap at 5%', 'link': 't'},
                     {'id': 'c4', 'org': 'O', 'room': 'R', 'at': '2026-12-13T02:00+05:30', 'writer': 'vp', 'text': 'Elsewhere', 'link': 'zz'}]}
        out = explain_fixture(extra)
        got = reasons(out, 'approval')
        self.assertEqual(out['support']['approval'], ['p2', 's2', 'c2'])
        self.assertEqual(got['p1'], 'superseded by a later policy')
        self.assertEqual(got['s1'], 'superseded by a later sign-off by the same officer')
        self.assertEqual(got['s3'], 'sign-off on another quote')
        self.assertEqual(got['s4'], 'sign-off by someone who is not the policy officer')
        self.assertEqual(got['c1'], 'superseded by a later instruction')
        self.assertEqual(got['c3'], 'chat not by the policy VP')
        self.assertEqual(got['c4'], 'chat linked to another task')
        self.assertEqual(out['price']['bps'], 1000)
        self.assertEqual([(c['id'], c['table'], c['percent'], c['relation']) for c in out['claims']], [('m1', 'mail', 3.0, 'lower'), ('c3', 'chat', 5.0, 'lower')])


class DraftTests(unittest.TestCase):
    def test_supplier_hold_shape_and_mark(self) -> None:
        draft = supplier_hold('PN-N12', 'desk@sup.example', 'Arjun Mehta')
        self.assertTrue(draft.body.startswith('HOLD PN-N12 / '))
        self.assertEqual(draft.to, 'desk@sup.example')
        self.assertTrue(render(draft).startswith(MARK))
        self.assertTrue(draft.body.rstrip().endswith('Arjun Mehta'))
        self.assertEqual(leaks(render(draft)), [])

    def test_reminder_modes_are_marked_and_clean(self) -> None:
        for mode in ('create', 'replace', 'keep'):
            text = render(reminder('Arjun Mehta', '2026-12-14T15:15+05:30', '2026-12-14T15:30+05:30', 'task1', mode, '2026-12-14T16:12+05:30'))
            self.assertIn(MARK, text)
            self.assertIn('Arjun Mehta', text)
            self.assertIn('14 Dec 15:15 IST', text)
            self.assertIn('14 Dec 15:30 IST', text)
            self.assertIn('task1', text)
            self.assertIn('already passed', text)
            self.assertEqual(leaks(text), [])

    def test_reminder_in_utc_is_shown_in_india_time(self) -> None:
        text = reminder('A', '2026-12-14T09:45+00:00', '2026-12-14T10:00+00:00', 't', 'create').body
        self.assertIn('15:15 IST', text)
        self.assertNotIn('already passed', text)

    def test_leaks_flags_money_limits_policy_and_approvals(self) -> None:
        for text in ('Increase of 8%', 'INR 5,00,000', 'about 500 bps', 'The limit is tight', 'per policy', 'VP approval pending',
                     'Finance has cleared it', 'sign-off done', 'the price rose', 'a 5 lakh rise', '₹100', 'basis points'):
            self.assertTrue(leaks(text), text)
        self.assertEqual(leaks('HOLD PN-N12 / Please keep our reserved bus capacity until the next day.'), [])


class DemoTests(unittest.TestCase):
    def demo(self, *args: str) -> str:
        done = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'demo.py'), str(PILOT)] + list(args), capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_question_output_carries_computed_values_and_evidence(self) -> None:
        a = by_q(run(PILOT)[0])[PILOT_QUESTION]
        text = self.demo('--question', PILOT_QUESTION)
        self.assertIn('SIMULATION', text)
        self.assertIn('(%d bps)' % a['price']['bps'], text)
        for value in (a['price']['quote'], a['price']['letter'], a['agreement']['source'], a['approval']['policy'], a['agreement']['lot']):
            self.assertIn(value, text)
        self.assertIn('Leak check: clean', text)
        self.assertIn('HOLD %s / ' % a['agreement']['lot'], text)
        self.assertIn('One record rejected', text)
        self.assertIn('Claimed percentages from the supplier named in the agreement', text)
        self.assertIn('not from the supplier named in the agreement)', text)
        tail = text.split('8. One record rejected')[1]
        self.assertIn('leaves out the mandatory Dispatch line', tail)
        self.assertIn('the real increase is %g%% (%d bps)' % (a['price']['bps'] / 100, a['price']['bps']), tail)
        self.assertEqual(text.count('8% in'), 1)

    def test_replay_lists_every_stop_of_the_task(self) -> None:
        task = json.loads(next(line for line in (PILOT / 'questions.jsonl').read_text().splitlines() if PILOT_QUESTION in line))['task']
        count = sum(json.loads(line)['task'] == task for line in (PILOT / 'questions.jsonl').read_text().splitlines())
        text = self.demo('--replay', task)
        self.assertEqual(text.count('\nStop '), count)
        self.assertIn('nothing changed since the previous stop', text)

    def test_duplicate_leaves_answers_unchanged(self) -> None:
        text = self.demo('--duplicate', PILOT_QUESTION)
        self.assertIn('unchanged: yes', text)
        self.assertIn('Rows written to the overlay: 0', text)
        self.assertFalse([p for p in (ROOT / 'scratch').glob('demo-*')])

    def test_update_applies_a_new_event_and_repeats_idempotently(self) -> None:
        with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests' / 'python')) as folder:
            event = Path(folder) / 'event.json'
            event.write_text(json.dumps({'id': 'xnewhold', 'org': 'TW', 'room': 'room0d8cfacf8903', 'at': '2026-12-14T16:15+05:30',
                                         'thread': 'mx', 'sender': 'arjun.mehta.cceb75b3@tamarind.example', 'to': 'pune.nights@copperleaf.example',
                                         'subject': 'Hold', 'body': 'HOLD PN-N12 / night', 'delivery': 'delivered', 'files': []}))
            text = self.demo('--update', str(event), 'mail')
        self.assertIn('follow-up receipt: none -> xnewhold', text)
        self.assertIn('changed nothing: yes', text)


if __name__ == '__main__':
    unittest.main()
