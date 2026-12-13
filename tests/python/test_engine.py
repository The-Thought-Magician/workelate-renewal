import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from renewal import engine  # noqa: E402
from renewal.engine import run, stream  # noqa: E402
from renewal.live import answers_of, apply_event, open_state  # noqa: E402
from renewal.load import dedupe, format_time, load, parse_time, stamp  # noqa: E402
from renewal.rules import whole  # noqa: E402
from renewal.text import addresses, charges, classify, source_terms, term_of, yearly  # noqa: E402
from renewal.view import View, has_access, scan_store  # noqa: E402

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
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests' / 'python')) as folder:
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
        with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests' / 'python')) as folder:
            revoke = {'id': 'a2', 'org': 'O', 'room': 'R', 'at': '2026-12-14T16:00+05:30', 'viewer': 'lead', 'state': 'revoke'}
            fixture(Path(folder), {'access': [revoke]})
            store = scan_store(load(Path(folder)))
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
        self.assertEqual(self.run_cli(), self.run_cli('--baseline'))

    def test_same_input_twice_is_byte_identical(self) -> None:
        self.assertEqual(self.run_cli(), self.run_cli())

    def test_cache_gives_same_answers(self) -> None:
        with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests' / 'python')) as cache:
            first = self.run_cli('--cache', cache)
            self.assertEqual(first, self.run_cli('--cache', cache))
            self.assertEqual(first, self.run_cli())


SECOND_ROOM = {
    'access': [{'id': 'a2', 'org': 'O', 'room': 'R2', 'at': '2026-12-01T00:00+05:30', 'viewer': 'lead', 'state': 'grant'}],
    'documents': [{'id': 'src2', 'org': 'O', 'room': 'R2', 'at': '2026-08-01T00:00+05:30', 'kind': 'agreement', 'status': 'signed',
                   'effective': '2026-08-02T00:00+05:30', 'parent': None,
                   'text': 'Schedule LT-2. Signed.\nFleet | INR 1,00,000 | month\nOnly offers from s@sup.example count.\n'
                           'Write to desk@sup.example before 2026-12-14T17:00+05:30 to keep 12 buses available until later.'}],
    'tasks': [{'id': 't2', 'org': 'O', 'room': 'R2', 'at': '2026-12-11T00:00+05:30', 'source': 'src2', 'owner': 'own',
               'due': '2026-12-14T15:30+05:30'}],
    'questions': [{'id': 'q2', 'org': 'O', 'viewer': 'lead', 'task': 't2', 'at': '2026-12-14T16:00+05:30'}],
}


def append(folder: Path, name: str, row: dict) -> None:
    with (folder / (name + '.jsonl')).open('a', encoding='utf-8') as out:
        out.write(json.dumps(row) + '\n')


def by_q(rows: list) -> dict:
    return {row['q']: row for row in rows}


class TempFolder(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory(dir=str(ROOT / 'tests' / 'python'))
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name) / 'data'
        self.folder.mkdir()
        fixture(self.folder, SECOND_ROOM)
        self.scratch = Path(holder.name)


class CacheTests(TempFolder):
    def lines(self, cache: Path) -> list:
        out = []
        stats = stream(self.folder, out.append, cache_dir=cache)
        return [out, stats]

    def test_one_change_recomputes_one_partition(self) -> None:
        cache = self.scratch / 'cache'
        first, stats = self.lines(cache)
        self.assertEqual((stats.recomputed, stats.total), (2, 2))
        self.assertEqual(len(list(cache.iterdir())), 2)
        with mock.patch.object(json, 'loads', wraps=json.loads) as parsed:
            again, stats = self.lines(cache)
        self.assertEqual((stats.recomputed, again, parsed.call_count), (0, first, 0))
        untouched = {p.name: p.read_bytes() for p in cache.iterdir()}
        append(self.folder, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        with mock.patch.object(engine, 'answer_partition', wraps=engine.answer_partition) as spy:
            changed, stats = self.lines(cache)
        self.assertEqual((stats.recomputed, stats.total, spy.call_count), (1, 2, 1))
        self.assertEqual(spy.call_args[0][1], ('O', 'R'))
        self.assertNotEqual(changed, first)
        after = {p.name: p.read_bytes() for p in cache.iterdir()}
        self.assertEqual(sum(after[n] != untouched[n] for n in untouched), 1)
        self.assertEqual(changed, [json.dumps(r) for r in run(self.folder)[0]])

    def test_staff_change_recomputes_the_org(self) -> None:
        cache = self.scratch / 'cache'
        self.lines(cache)
        append(self.folder, 'staff', {'id': 'own', 'org': 'O', 'email': 'new@x.example'})
        self.assertEqual(self.lines(cache)[1].recomputed, 2)

    def test_stale_partition_files_are_removed(self) -> None:
        cache = self.scratch / 'cache'
        self.lines(cache)
        questions = self.folder / 'questions.jsonl'
        questions.write_text(''.join(line for line in questions.read_text().splitlines(True) if '"q1"' in line), encoding='utf-8')
        self.assertEqual((self.lines(cache)[1].total, len(list(cache.iterdir()))), (1, 1))

    def test_loser_copy_in_another_room_invalidates_the_winner_room(self) -> None:
        cache = self.scratch / 'cache'
        append(self.folder, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        self.lines(cache)
        moved = dict(hold('m1', '2026-12-14T15:00+05:30'), room='R2', at='2026-12-14T15:10+05:30')
        append(self.folder, 'mail', moved)
        out, stats = self.lines(cache)
        self.assertEqual(stats.recomputed, 2)
        self.assertEqual(out, [json.dumps(r) for r in run(self.folder, baseline=True)[0]])


class LiveTests(TempFolder):
    def reference(self, name: str, row: dict) -> dict:
        copy = self.scratch / 'reference'
        shutil.copytree(self.folder, copy)
        append(copy, name, row)
        return by_q(run(copy)[0])

    def check(self, name: str, row: dict, expected_q: set) -> None:
        wanted = self.reference(name, row)
        state = open_state(self.folder, self.scratch / 'overlay')
        self.addCleanup(state.close)
        got = by_q(apply_event(state, name, row))
        self.assertEqual(set(got), expected_q)
        self.assertEqual(got, {q: wanted[q] for q in expected_q})

    def test_event_matches_a_batch_run_on_the_appended_folder(self) -> None:
        self.check('mail', hold('m1', '2026-12-14T15:00+05:30'), {'q1'})

    def test_event_changes_only_its_own_room(self) -> None:
        state = open_state(self.folder, self.scratch / 'overlay')
        self.addCleanup(state.close)
        before = by_q(answers_of(state, ('O', 'R2')))
        got = apply_event(state, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        self.assertEqual([r['q'] for r in got], ['q1'])
        self.assertEqual(got[0]['followup']['state'], 'kept')
        self.assertEqual(by_q(answers_of(state, ('O', 'R2'))), before)

    def test_applying_a_duplicate_changes_nothing(self) -> None:
        state = open_state(self.folder, self.scratch / 'overlay')
        self.addCleanup(state.close)
        row = hold('m1', '2026-12-14T15:00+05:30')
        first = apply_event(state, 'mail', row)
        size = (self.scratch / 'overlay' / 'mail.jsonl').stat().st_size
        self.assertEqual(apply_event(state, 'mail', row), first)
        self.assertEqual((self.scratch / 'overlay' / 'mail.jsonl').stat().st_size, size)

    def test_input_files_are_never_modified(self) -> None:
        def snapshot() -> dict:
            return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.folder.iterdir()}

        before = snapshot()
        state = open_state(self.folder, self.scratch / 'overlay')
        self.addCleanup(state.close)
        apply_event(state, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        apply_event(state, 'staff', {'id': 'own', 'org': 'O', 'email': 'new@x.example'})
        apply_event(state, 'questions', {'id': 'q3', 'org': 'O', 'viewer': 'lead', 'task': 't2', 'at': '2026-12-14T15:00+05:30'})
        self.assertEqual(snapshot(), before)

    def test_a_reopened_state_sees_the_overlay_events(self) -> None:
        state = open_state(self.folder, self.scratch / 'overlay')
        expected = apply_event(state, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        state.close()
        with (self.scratch / 'overlay' / 'mail.jsonl').open('ab') as torn:
            torn.write(b'{"id":"half')
        again = open_state(self.folder, self.scratch / 'overlay')
        self.addCleanup(again.close)
        self.assertEqual(answers_of(again, ('O', 'R')), expected)
        self.assertEqual(apply_event(again, 'mail', hold('m1', '2026-12-14T15:00+05:30')), expected)

    def test_differing_repeat_keeps_the_later_at(self) -> None:
        append(self.folder, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        late = dict(hold('m1', '2026-12-14T15:20+05:30'), sender='lead@x.example')
        self.check('mail', late, {'q1'})

    def test_earlier_at_repeat_loses(self) -> None:
        append(self.folder, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        before = by_q(run(self.folder)[0])
        state = open_state(self.folder, self.scratch / 'overlay')
        self.addCleanup(state.close)
        self.assertEqual(by_q(apply_event(state, 'mail', hold('m1', '2026-12-14T14:00+05:30', sender='x@y.example'))), {'q1': before['q1']})

    def test_repeat_moved_to_another_room_updates_both(self) -> None:
        append(self.folder, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        moved = dict(hold('m1', '2026-12-14T15:10+05:30'), room='R2')
        wanted = self.reference('mail', moved)
        state = open_state(self.folder, self.scratch / 'overlay')
        self.addCleanup(state.close)
        answers_of(state, ('O', 'R'))
        self.assertEqual(by_q(apply_event(state, 'mail', moved)), {'q2': wanted['q2']})
        self.assertEqual(by_q(answers_of(state, ('O', 'R'))), {'q1': wanted['q1']})

    def test_staff_event_reanswers_the_org(self) -> None:
        self.check('staff', {'id': 'own', 'org': 'O', 'email': 'new@x.example'}, {'q1', 'q2'})

    def test_task_and_question_events(self) -> None:
        self.check('tasks', {'id': 't', 'org': 'O', 'room': 'R', 'at': '2026-12-11T00:00+05:30', 'source': 'src', 'owner': 'lead',
                             'due': '2026-12-14T15:30+05:30'}, {'q1'})
        self.setUp()
        self.check('questions', {'id': 'q3', 'org': 'O', 'viewer': 'lead', 'task': 't2', 'at': '2026-12-14T15:00+05:30'}, {'q2', 'q3'})

    def test_new_task_moves_orphan_questions(self) -> None:
        orphan = {'id': 'q9', 'org': 'O', 'viewer': 'lead', 'task': 't9', 'at': '2026-12-14T16:00+05:30'}
        append(self.folder, 'questions', orphan)
        task = {'id': 't9', 'org': 'O', 'room': 'R2', 'at': '2026-12-11T00:00+05:30', 'source': 'src2', 'owner': 'own',
                'due': '2026-12-14T15:30+05:30'}
        state = open_state(self.folder, self.scratch / 'overlay')
        self.addCleanup(state.close)
        self.assertEqual(by_q(answers_of(state, ('O', None)))['q9']['agreement'], None)
        wanted = self.reference('tasks', task)
        self.assertEqual(by_q(apply_event(state, 'tasks', task)), {q: wanted[q] for q in ('q2', 'q9')})
        self.assertEqual(by_q(answers_of(state, ('O', None))), {})

    def test_unknown_table_is_refused(self) -> None:
        state = open_state(self.folder, self.scratch / 'overlay')
        self.addCleanup(state.close)
        with self.assertRaises(ValueError):
            apply_event(state, 'nope', {'id': 'x', 'org': 'O'})

    def test_cache_is_capped(self) -> None:
        state = open_state(self.folder, self.scratch / 'overlay', capacity=1)
        self.addCleanup(state.close)
        answers_of(state, ('O', 'R'))
        answers_of(state, ('O', 'R2'))
        self.assertEqual(list(state.cache), [('O', 'R2')])


if __name__ == '__main__':
    unittest.main()
