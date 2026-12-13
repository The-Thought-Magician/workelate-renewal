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
from renewal.rules import charges, whole, yearly  # noqa: E402
from renewal.view import View, has_access, indexed_store, scan_store  # noqa: E402

PILOT = ROOT / 'challenge' / 'data' / '1000' / 'renewal'
TABLES = ['access', 'chat', 'documents', 'handoffs', 'mail', 'policy', 'reminders', 'signoffs', 'staff', 'tasks']
AGREEMENT = ('Schedule LT-1. Signed.\nFleet | INR 1,00,000 | month\n'
             'Only offers from s@sup.example count.\n'
             'Write to desk@sup.example before 2026-12-14T17:00+05:30 to keep 12 buses available until later.')


def fixture(folder: Path, extra: dict, question_at: str = '2026-12-14T16:00+05:30') -> None:
    base = {
        'access': [{'id': 'a1', 'org': 'O', 'room': 'R', 'at': '2026-12-01T00:00+05:30', 'viewer': 'lead', 'state': 'grant'}],
        'documents': [{'id': 'src', 'org': 'O', 'room': 'R', 'at': '2026-08-01T00:00+05:30', 'kind': 'agreement', 'status': 'signed',
                       'effective': '2026-08-02T00:00+05:30', 'parent': None, 'text': AGREEMENT}],
        'staff': [{'id': 'own', 'org': 'O', 'email': 'own@x.example'}, {'id': 'lead', 'org': 'O', 'email': 'lead@x.example'}],
        'tasks': [{'id': 't', 'org': 'O', 'room': 'R', 'at': '2026-12-11T00:00+05:30', 'source': 'src', 'owner': 'own',
                   'due': '2026-12-14T15:30+05:30'}],
        'questions': [{'id': 'q1', 'org': 'O', 'viewer': 'lead', 'task': 't', 'at': question_at}],
    }
    for name in TABLES + ['questions']:
        rows = base.get(name, []) + extra.get(name, [])
        (folder / (name + '.jsonl')).write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')


def run_folder(extra: dict, question_at: str = '2026-12-14T16:00+05:30') -> dict:
    with tempfile.TemporaryDirectory(dir=str(ROOT / 'tests')) as folder:
        fixture(Path(folder), extra, question_at)
        answers, _ = run(Path(folder))
    return answers[0]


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
        self.assertEqual([c[1] for c in charges(text)], [400000, 1234567, 9])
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
