import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from renewal.engine import answer, run  # noqa: E402
from renewal.load import dedupe, format_time, load, parse_time, stamp  # noqa: E402
from renewal.rules import whole  # noqa: E402
from renewal.text import addresses, charges, classify, source_terms, term_of, yearly  # noqa: E402
from renewal.view import View, has_access, indexed_store, scan_store  # noqa: E402

PILOT = ROOT / 'challenge' / 'data' / '1000' / 'renewal'
TABLES = ['access', 'chat', 'documents', 'handoffs', 'mail', 'policy', 'reminders', 'signoffs', 'staff', 'tasks']
AGREEMENT = ('Schedule LT-1. Signed.\nFleet | INR 1,00,000 | month\n'
             'Only offers from s@sup.example count.\n'
             'Write to desk@sup.example before 2026-12-14T17:00+05:30 to keep 12 buses available until later.')


def fixture(folder: Path, extra: dict, question_at: str = '2026-12-14T16:00+05:30', text: str = AGREEMENT) -> None:
    base = {
        'access': [{'id': 'a1', 'org': 'O', 'room': 'R', 'at': '2026-12-01T00:00+05:30', 'viewer': 'lead', 'state': 'grant'}],
        'documents': [{'id': 'src', 'org': 'O', 'room': 'R', 'at': '2026-08-01T00:00+05:30', 'kind': 'agreement', 'status': 'signed',
                       'effective': '2026-08-02T00:00+05:30', 'parent': None, 'text': text}],
        'staff': [{'id': 'own', 'org': 'O', 'email': 'own@x.example'}, {'id': 'lead', 'org': 'O', 'email': 'lead@x.example'}],
        'tasks': [{'id': 't', 'org': 'O', 'room': 'R', 'at': '2026-12-11T00:00+05:30', 'source': 'src', 'owner': 'own',
                   'due': '2026-12-14T15:30+05:30'}],
        'questions': [{'id': 'q1', 'org': 'O', 'viewer': 'lead', 'task': 't', 'at': question_at}],
    }
    for name in TABLES + ['questions']:
        rows = base.get(name, []) + extra.get(name, [])
        (folder / (name + '.jsonl')).write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')


def run_all(extra: dict, question_at: str = '2026-12-14T16:00+05:30', text: str = AGREEMENT) -> list:
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests')) as folder:
        fixture(Path(folder), extra, question_at, text)
        answers, _ = run(Path(folder))
    return answers


def run_folder(extra: dict, question_at: str = '2026-12-14T16:00+05:30', text: str = AGREEMENT) -> dict:
    return run_all(extra, question_at, text)[0]


def hold(mid: str, at: str, delivery: str = 'delivered', sender: str = 'own@x.example', body: str = 'HOLD LT-1 / night') -> dict:
    return {'id': mid, 'org': 'O', 'room': 'R', 'at': at, 'sender': sender, 'to': 'desk@sup.example', 'body': body,
            'delivery': delivery, 'files': []}


class TimeTests(unittest.TestCase):
    def test_offsets_compare_as_instants(self) -> None:
        self.assertEqual(parse_time('2026-12-14T10:00+00:00'), parse_time('2026-12-14T15:30+05:30'))
        self.assertEqual(parse_time('2026-12-14T10:00Z'), parse_time('2026-12-14T15:30+05:30'))

    def test_output_in_india_time_to_the_minute(self) -> None:
        self.assertEqual(format_time(parse_time('2026-12-14T10:00+00:00')), '2026-12-14T15:30+05:30')

    def test_bps_rounds_halves_away_from_zero(self) -> None:
        self.assertEqual(whole(Fraction(5, 2)), 3)
        self.assertEqual(whole(Fraction(-5, 2)), -3)
        self.assertEqual(whole(Fraction(7, 3)), 2)

    def test_comma_grouping_and_terms(self) -> None:
        text = 'Fleet | INR 4,00,000 | month\nFleet | INR 1,234,567 | year\nDeposit | INR 9 | once'
        self.assertEqual([c.amount for c in charges(text)], [400000, 1234567])
        self.assertEqual(yearly(text, 'fleet'), 4800000 + 1234567)


class DuplicateTests(unittest.TestCase):
    def test_identical_duplicate_is_one_event(self) -> None:
        row = stamp({'id': 'x', 'at': '2026-12-14T10:00+00:00', 'v': 1}, 0)
        rows, repeats, differing = dedupe([row, dict(row, _n=1)])
        self.assertEqual((len(rows), repeats, differing), (1, 1, 0))

    def test_differing_duplicate_keeps_later_recorded(self) -> None:
        old = stamp({'id': 'x', 'at': '2026-12-14T10:00+00:00', 'v': 1}, 0)
        new = stamp({'id': 'x', 'at': '2026-12-14T16:00+05:30', 'v': 2}, 1)
        rows, repeats, differing = dedupe([new, old])
        self.assertEqual([r['v'] for r in rows], [2])
        self.assertEqual((repeats, differing), (1, 1))


class IsolationTests(unittest.TestCase):
    def test_same_id_in_two_orgs_keeps_both(self) -> None:
        rows, repeats, _ = dedupe([stamp({'id': 'x', 'org': 'A', 'v': 1}, 0), stamp({'id': 'x', 'org': 'B', 'v': 2}, 1)])
        self.assertEqual(([r['v'] for r in rows], repeats), ([1, 2], 0))

    def test_rows_without_at_keep_the_later_file_copy(self) -> None:
        rows, repeats, differing = dedupe([stamp({'id': 's', 'org': 'A', 'v': 1}, 0), stamp({'id': 's', 'org': 'A', 'v': 2}, 1)])
        self.assertEqual(([r['v'] for r in rows], repeats, differing), ([2], 1, 1))
        same, _, _ = dedupe([stamp({'id': 's', 'org': 'A', 'v': 1}, 0), stamp({'id': 's', 'org': 'A', 'v': 1}, 1)])
        self.assertEqual(len(same), 1)

    def test_other_org_with_same_ids_answers_its_own_data(self) -> None:
        other = AGREEMENT.replace('LT-1', 'PX-9').replace('2026-12-14T17:00', '2026-12-14T18:00')
        extra = {
            'access': [{'id': 'a1', 'org': 'P', 'room': 'R', 'at': '2026-12-01T00:00+05:30', 'viewer': 'lead', 'state': 'grant'}],
            'documents': [{'id': 'src', 'org': 'P', 'room': 'R', 'at': '2026-08-01T00:00+05:30', 'kind': 'agreement',
                           'status': 'signed', 'effective': '2026-08-02T00:00+05:30', 'parent': None, 'text': other}],
            'staff': [{'id': 'own', 'org': 'P', 'email': 'own@p.example'}, {'id': 'lead', 'org': 'P', 'email': 'lead@p.example'}],
            'tasks': [{'id': 't', 'org': 'P', 'room': 'R', 'at': '2026-12-11T00:00+05:30', 'source': 'src', 'owner': 'own',
                       'due': '2026-12-14T15:30+05:30'}],
            'questions': [{'id': 'q2', 'org': 'P', 'viewer': 'lead', 'task': 't', 'at': '2026-12-14T16:00+05:30'}],
        }
        first, second = run_all(extra)
        self.assertEqual((first['agreement']['lot'], first['agreement']['cutoff']), ('LT-1', '2026-12-14T17:00+05:30'))
        self.assertEqual((second['agreement']['lot'], second['agreement']['cutoff']), ('PX-9', '2026-12-14T18:00+05:30'))
        self.assertEqual(second['followup']['owner'], 'own')

    def test_hold_from_other_org_does_not_count(self) -> None:
        stray = dict(hold('m1', '2026-12-14T15:00+05:30'), org='P')
        self.assertEqual(run_folder({'mail': [stray]})['followup']['receipt'], None)


class ExtractionTests(unittest.TestCase):
    def terms(self, text: str, typed: tuple = (None, None, None, None)) -> tuple:
        with contextlib.redirect_stderr(io.StringIO()):
            found = source_terms('t', text, typed)
        return found.lot, found.desk, found.cutoff, found.sender

    def test_reworded_agreement_sentences(self) -> None:
        text = ('Night shift renewal\nSchedule code: NK-E7\nReservation requests go to Bookings@X.example and must arrive '
                'before 2026-12-14T18:00+05:30.\nQuotations count only when mailed from sales@x.example.\n'
                'Use HOLD followed by the schedule code.')
        self.assertEqual(self.terms(text), ('NK-E7', 'bookings@x.example', parse_time('2026-12-14T18:00+05:30'), 'sales@x.example'))

    def test_booking_desk_and_cutoff_in_separate_sentences(self) -> None:
        text = 'Lot 77-B.\nBooking desk: hold@x.example.\nCut-off: 2026-12-14T12:30+00:00.\nWe accept quotes sent by q@x.example only.'
        self.assertEqual(self.terms(text), ('77-B', 'hold@x.example', parse_time('2026-12-14T18:00+05:30'), 'q@x.example'))

    def test_typed_fields_win_over_text(self) -> None:
        found = self.terms('Schedule A-1.\nWrite to a@x.example before 2026-12-14T17:00+05:30 to keep 2 buses.',
                           ('B-2', 'b@x.example', '2026-12-14T16:00+05:30', 'c@x.example'))
        self.assertEqual(found, ('B-2', 'b@x.example', parse_time('2026-12-14T16:00+05:30'), 'c@x.example'))

    def test_missing_field_is_reported_with_record_id(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            source_terms('rec-9', 'Schedule Z-1.\nOnly offers from s@x.example count.', (None,) * 4)
        self.assertIn('rec-9', err.getvalue())
        self.assertIn('desk', err.getvalue())

    def test_missing_desk_nulls_only_what_depends_on_it(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            result = run_folder({}, text='Schedule Z-2.\nFleet | INR 1,00,000 | month\nOnly offers from s@sup.example count.')
        self.assertEqual((result['agreement']['lot'], result['agreement']['desk'], result['agreement']['original']), ('Z-2', None, 1200000))
        self.assertEqual((result['followup'], result['next']), (None, None))
        self.assertIsNotNone(result['approval'])

    def test_charge_labels(self) -> None:
        for label, kind in (('Fleet hire', 'fleet'), ('Dispatch service', 'dispatch'), ('Standby buses', 'standby'),
                            ('Credit', 'credit'), ('Mobilization', 'mobilisation'), ('Set-up', 'mobilisation'),
                            ('Optional dispatch', 'dispatch'), ('Optional GPS', None), ('Optional standby', None),
                            ('GPS tracking', None), ('Taxes', None), ('Refundable deposit', None), ('Fit-out works', None),
                            ('Fleet deposit', None), ('Parking', None)):
            self.assertEqual(classify(label), kind, label)

    def test_terms(self) -> None:
        for printed, kind in (('month', 'month'), ('per month', 'month'), ('monthly', 'month'), ('pm', 'month'), ('/month', 'month'),
                              ('year', 'year'), ('yearly', 'year'), ('annual', 'year'), ('per year', 'year'), ('pa', 'year'),
                              ('once', 'once'), ('one-time', 'once'), ('One off', 'once'), ('weekly', None)):
            self.assertEqual(term_of(printed), kind, printed)

    def test_amount_and_separator_forms(self) -> None:
        text = 'Fleet | Rs 1,00,000 | per month\nDispatch: \u20b95,000 monthly\nStandby buses | 2,50,000 | annual\nFleet | INR 7 | fortnight'
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            found = charges(text, 'rec-3')
        self.assertEqual([(c.kind, c.amount, c.term) for c in found],
                         [('fleet', 100000, 'month'), ('dispatch', 5000, 'month'), ('standby', 250000, 'year')])
        self.assertIn('fortnight', err.getvalue())
        self.assertIn('rec-3', err.getvalue())

    def test_addresses_from_header_forms(self) -> None:
        self.assertEqual(addresses('Sales Desk <Sales@X.Example>'), ['sales@x.example'])
        self.assertEqual(addresses('plain@x.example'), ['plain@x.example'])

    def test_quote_with_reworded_lines_and_display_sender(self) -> None:
        quote = {'id': 'qd', 'org': 'O', 'room': 'R', 'at': '2026-12-14T10:00+05:30', 'kind': 'quotation', 'status': 'issued',
                 'effective': '2026-12-14T10:00+05:30', 'parent': 'src', 'revision': 1, 'lot': 'LT-1', 'access_ends': None,
                 'text': 'Fleet hire: Rs 1,10,000 per month\nDispatch: 0 monthly\nMobilization: INR 5,000 one-time\n'
                         'GPS tracking (optional): 9,000 per month\nSecurity deposit, refundable: 1,80,000 once'}
        mail = {'id': 'mq', 'org': 'O', 'room': 'R', 'at': '2026-12-14T10:05+05:30', 'sender': 'Sales <S@SUP.EXAMPLE>',
                'to': 'lead@x.example', 'subject': 's', 'body': 'attached', 'delivery': 'received', 'files': ['qd']}
        price = run_folder({'documents': [quote], 'mail': [mail]})['price']
        self.assertEqual(price, {'quote': 'qd', 'letter': 'mq', 'annual': 1320000, 'increase': 120000, 'bps': 1000, 'year_one': 1325000})

    def test_hold_mail_with_display_names(self) -> None:
        mail = hold('m1', '2026-12-14T15:00+05:30', sender='Owner <OWN@x.example>')
        mail['to'] = 'Desk <DESK@sup.example>'
        self.assertEqual(run_folder({'mail': [mail]})['followup']['receipt'], 'm1')


class BoundaryTests(unittest.TestCase):
    def test_access_grant_inclusive_revoke_exclusive(self) -> None:
        with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests')) as folder:
            revoke = {'id': 'a2', 'org': 'O', 'room': 'R', 'at': '2026-12-14T16:00+05:30', 'viewer': 'lead', 'state': 'revoke'}
            fixture(Path(folder), {'access': [revoke]})
            store = indexed_store(load(Path(folder)))
            for clock, expected in (('2026-12-14T15:59+05:30', True), ('2026-12-14T16:00+05:30', False)):
                self.assertEqual(has_access(View(store, 'O', 'R', 'lead', parse_time(clock))), expected)

    def test_no_grant_gives_all_null(self) -> None:
        result = run_folder({'access': [{'id': 'a2', 'org': 'O', 'room': 'R', 'at': '2026-12-14T15:00+05:30',
                                         'viewer': 'lead', 'state': 'revoke'}]})
        self.assertEqual([result[g] for g in ('agreement', 'price', 'approval', 'followup', 'next')], [None] * 5)

    def test_agreement_terms_and_original_annual(self) -> None:
        result = run_folder({})
        self.assertEqual(result['agreement'], {'source': 'src', 'riders': [], 'lot': 'LT-1', 'desk': 'desk@sup.example',
                                               'cutoff': '2026-12-14T17:00+05:30', 'original': 1200000, 'current': 1200000})

    def test_rider_effective_start_inclusive(self) -> None:
        rider = {'id': 'r1', 'org': 'O', 'room': 'R', 'at': '2026-12-10T00:00+05:30', 'kind': 'amendment', 'status': 'signed',
                 'effective': '2026-12-14T16:00+05:30', 'parent': 'src', 'series': 'B', 'text': 'Standby vehicles | INR 10,000 | month'}
        self.assertEqual(run_folder({'documents': [rider]})['agreement']['current'], 1320000)
        self.assertEqual(run_folder({'documents': [rider]}, '2026-12-14T15:59+05:30')['agreement']['current'], 1200000)

    def test_hold_before_cutoff_is_kept_and_cutoff_is_exclusive(self) -> None:
        kept = run_folder({'mail': [hold('m1', '2026-12-14T15:30+05:30')]})
        self.assertEqual((kept['followup']['state'], kept['followup']['receipt'], kept['next']['action']), ('kept', 'm1', 'closed'))
        self.assertEqual(kept['next']['reminder'], 'none')
        self.assertIsNone(kept['next']['ring'])
        late = run_folder({'mail': [hold('m2', '2026-12-14T16:59+05:30')]}, '2026-12-14T16:59+05:30')
        self.assertEqual(late['followup']['state'], 'late')
        at_cutoff = run_folder({'mail': [hold('m3', '2026-12-14T17:00+05:30')]}, '2026-12-14T17:01+05:30')
        self.assertEqual((at_cutoff['followup']['state'], at_cutoff['next']['action']), ('expired', 'escalate'))

    def test_draft_and_wrong_lot_do_not_count(self) -> None:
        mail = [hold('m1', '2026-12-14T15:00+05:30', delivery='draft'),
                hold('m2', '2026-12-14T15:00+05:30', body='HOLD LT-1-B / night')]
        result = run_folder({'mail': mail})
        self.assertEqual((result['followup']['state'], result['next']['action'], result['next']['ring']),
                         ('overdue', 'request_hold', '2026-12-14T15:15+05:30'))


class ModeTests(unittest.TestCase):
    def run_cli(self, *args: str) -> bytes:
        return subprocess.run([sys.executable, str(ROOT / 'run.py'), str(PILOT), *args], check=True,
                              capture_output=True).stdout

    def test_baseline_equals_indexed(self) -> None:
        db = load(PILOT)
        indexed, scan = indexed_store(db), scan_store(db)
        self.assertEqual([answer(indexed, q) for q in db.questions], [answer(scan, q) for q in db.questions])
        self.assertEqual(self.run_cli(), self.run_cli('--baseline'))

    def test_same_input_twice_is_byte_identical(self) -> None:
        self.assertEqual(self.run_cli(), self.run_cli())

    def test_cache_gives_same_answers(self) -> None:
        with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests')) as cache:
            first = self.run_cli('--cache', cache)
            self.assertEqual(first, self.run_cli('--cache', cache))
            self.assertEqual(first, self.run_cli())


if __name__ == '__main__':
    unittest.main()
