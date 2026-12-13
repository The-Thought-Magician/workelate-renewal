import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from renewal import engine  # noqa: E402
from renewal.engine import run, stream  # noqa: E402
from renewal.live import answers_of, apply_event, open_state  # noqa: E402
from tests.test_engine import fixture, hold  # noqa: E402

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
        holder = tempfile.TemporaryDirectory(dir=str(ROOT / 'tests'))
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
        state = open_state(self.folder)
        self.addCleanup(state.close)
        got = by_q(apply_event(state, name, row))
        self.assertEqual(set(got), expected_q)
        self.assertEqual(got, {q: wanted[q] for q in expected_q})
        self.assertEqual(by_q(run(self.folder)[0]), wanted)

    def test_event_matches_a_batch_run_on_the_appended_folder(self) -> None:
        self.check('mail', hold('m1', '2026-12-14T15:00+05:30'), {'q1'})

    def test_event_changes_only_its_own_room(self) -> None:
        state = open_state(self.folder)
        self.addCleanup(state.close)
        before = by_q(answers_of(state, ('O', 'R2')))
        got = apply_event(state, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        self.assertEqual([r['q'] for r in got], ['q1'])
        self.assertEqual(got[0]['followup']['state'], 'kept')
        self.assertEqual(by_q(answers_of(state, ('O', 'R2'))), before)

    def test_applying_a_duplicate_changes_nothing(self) -> None:
        state = open_state(self.folder)
        self.addCleanup(state.close)
        row = hold('m1', '2026-12-14T15:00+05:30')
        first = apply_event(state, 'mail', row)
        size = (self.folder / 'mail.jsonl').stat().st_size
        self.assertEqual(apply_event(state, 'mail', row), first)
        self.assertEqual((self.folder / 'mail.jsonl').stat().st_size, size)

    def test_differing_repeat_keeps_the_later_at(self) -> None:
        append(self.folder, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        late = dict(hold('m1', '2026-12-14T15:20+05:30'), sender='lead@x.example')
        self.check('mail', late, {'q1'})

    def test_earlier_at_repeat_loses(self) -> None:
        append(self.folder, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        before = by_q(run(self.folder)[0])
        state = open_state(self.folder)
        self.addCleanup(state.close)
        self.assertEqual(by_q(apply_event(state, 'mail', hold('m1', '2026-12-14T14:00+05:30', sender='x@y.example'))), {'q1': before['q1']})

    def test_repeat_moved_to_another_room_updates_both(self) -> None:
        append(self.folder, 'mail', hold('m1', '2026-12-14T15:00+05:30'))
        moved = dict(hold('m1', '2026-12-14T15:10+05:30'), room='R2')
        wanted = self.reference('mail', moved)
        state = open_state(self.folder)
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
        state = open_state(self.folder)
        self.addCleanup(state.close)
        self.assertEqual(by_q(answers_of(state, ('O', None)))['q9']['agreement'], None)
        wanted = self.reference('tasks', task)
        self.assertEqual(by_q(apply_event(state, 'tasks', task)), {q: wanted[q] for q in ('q2', 'q9')})
        self.assertEqual(by_q(answers_of(state, ('O', None))), {})

    def test_unknown_table_is_refused(self) -> None:
        state = open_state(self.folder)
        self.addCleanup(state.close)
        with self.assertRaises(ValueError):
            apply_event(state, 'nope', {'id': 'x', 'org': 'O'})

    def test_cache_is_capped(self) -> None:
        state = open_state(self.folder, capacity=1)
        self.addCleanup(state.close)
        answers_of(state, ('O', 'R'))
        answers_of(state, ('O', 'R2'))
        self.assertEqual(list(state.cache), [('O', 'R2')])


if __name__ == '__main__':
    unittest.main()
