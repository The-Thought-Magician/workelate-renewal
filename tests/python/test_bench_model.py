import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts import bench_model  # noqa: E402
from renewal import llm  # noqa: E402

PILOT = str(ROOT / 'challenge' / 'data' / '1000' / 'renewal')
EXAMPLES = ['{"q": "a"}', '{"q": "b"}']


class Home(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        patch = mock.patch.dict(os.environ, {'RENEWAL_HOME': self.dir.name, 'GEMINI_API_KEY': 'k'})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.dir.cleanup)
        cost = mock.patch.object(llm, 'COST', llm.CostLog(os.path.join(self.dir.name, 'cost.jsonl')))
        cost.start()
        self.addCleanup(cost.stop)


class Prompt(unittest.TestCase):
    def test_tables_in_and_checks_out(self) -> None:
        chunk = bench_model.plan(PILOT)[0]
        prompt = bench_model.build_prompt(PILOT, EXAMPLES, chunk)
        for name in bench_model.tables(PILOT):
            self.assertIn('## ' + name, prompt)
        self.assertNotIn('## checks.jsonl', prompt)
        with open(os.path.join(PILOT, 'checks.jsonl'), encoding='utf-8') as source:
            self.assertNotIn(source.readline().strip(), prompt)
        self.assertIn('questions.jsonl', prompt)
        self.assertIn('{"q": "b"}', prompt)
        self.assertIn('different data set', prompt)

    def test_examples_come_from_the_large_set(self) -> None:
        self.assertIn('10000', bench_model.EXAMPLE_FOLDER)
        lines = bench_model.example_lines()
        with open(os.path.join(PILOT, 'questions.jsonl'), encoding='utf-8') as source:
            pilot_ids = {json.loads(x)['id'] for x in source}
        self.assertEqual(len(lines), 2)
        self.assertFalse({json.loads(x)['q'] for x in lines} & pilot_ids)


class Chunks(unittest.TestCase):
    def setUp(self) -> None:
        self.chunks = bench_model.plan(PILOT)
        self.rooms = {(r['org'], r['id']): r['room'] for _, r in bench_model.read_raw(PILOT, 'tasks.jsonl')}

    def test_every_question_in_one_chunk_within_the_limit(self) -> None:
        ids = [q for c in self.chunks for q in c['ids']]
        self.assertEqual(sorted(ids), sorted(bench_model.question_ids(PILOT)))
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(0 < len(c['ids']) <= bench_model.CHUNK_LIMIT for c in self.chunks))
        self.assertEqual(len({c['name'] for c in self.chunks}), len(self.chunks))

    def test_whole_rooms_only(self) -> None:
        seen = [room for c in self.chunks for room in c['rooms']]
        self.assertEqual(len(seen), len(set(seen)))
        for _, q in bench_model.read_raw(PILOT, 'questions.jsonl'):
            chunk = next(c for c in self.chunks if q['id'] in c['ids'])
            self.assertIn((q['org'], self.rooms[(q['org'], q['task'])]), chunk['rooms'])

    def test_other_rooms_out_and_roomless_rows_in_every_chunk(self) -> None:
        for chunk in self.chunks:
            prompt = bench_model.build_prompt(PILOT, EXAMPLES, chunk)
            for name in bench_model.tables(PILOT):
                for line, row in bench_model.read_raw(PILOT, name):
                    if name == 'questions.jsonl':
                        expected = row['id'] in chunk['ids']
                    else:
                        expected = 'room' not in row or (row['org'], row['room']) in chunk['rooms']
                    self.assertEqual(line in prompt, expected, name)
        self.assertTrue(any('room' not in r for _, r in bench_model.read_raw(PILOT, 'staff.jsonl')))


class Count(Home):
    def test_one_count_call_per_chunk(self) -> None:
        paths = []
        with mock.patch.object(bench_model, 'example_lines', return_value=EXAMPLES), \
                mock.patch.object(bench_model, 'post', side_effect=lambda p, b: paths.append(p) or {'totalTokens': 100}):
            bench_model.count(PILOT)
        self.assertEqual(paths, ['models/%s:countTokens' % bench_model.MODEL] * len(bench_model.plan(PILOT)))


class Submit(Home):
    def test_one_batch_with_a_request_per_chunk(self) -> None:
        bodies = []
        with mock.patch.object(bench_model, 'example_lines', return_value=EXAMPLES), \
                mock.patch.object(bench_model, 'post', side_effect=lambda p, b: bodies.append((p, b)) or {'name': 'batches/1'}):
            bench_model.submit(PILOT)
        self.assertEqual([p for p, _ in bodies], ['models/%s:batchGenerateContent' % bench_model.MODEL])
        requests = bodies[0][1]['batch']['input_config']['requests']['requests']
        self.assertEqual([r['metadata']['key'] for r in requests], [c['name'] for c in bench_model.plan(PILOT)])
        for r in requests:
            self.assertEqual(r['request']['generation_config'], {'max_output_tokens': 65536, 'temperature': 0})

    def test_second_job_refused(self) -> None:
        calls = []
        with mock.patch.object(bench_model, 'example_lines', return_value=EXAMPLES), \
                mock.patch.object(bench_model, 'post', side_effect=lambda p, b: calls.append(p) or {'name': 'batches/1'}):
            bench_model.submit(PILOT)
            with self.assertRaises(SystemExit):
                bench_model.submit(PILOT)
            self.assertEqual(len(calls), 1)
            job = bench_model.load_job()
            job['state'] = 'SUCCEEDED'
            bench_model.save_job(job)
            bench_model.submit(PILOT)
            self.assertEqual(len(calls), 2)


class Fetch(Home):
    def reply(self, texts: list, state: str = 'JOB_STATE_SUCCEEDED', reasons: tuple = ()) -> dict:
        items = [{'metadata': {'key': 'chunk%d' % (i + 1)}, 'response': {
            'candidates': [dict({'content': {'parts': [{'text': t}]}}, **({'finishReason': reasons[i]} if reasons else {}))],
            'usageMetadata': {'promptTokenCount': 1000, 'candidatesTokenCount': 200, 'thoughtsTokenCount': 50}}} for i, t in enumerate(texts)]
        return {'name': 'batches/1', 'metadata': {'state': state, 'createTime': '2026-12-14T10:01:00Z', 'endTime': '2026-12-14T10:10:00Z'},
                'response': {'inlinedResponses': {'inlinedResponses': items}}}

    def run_fetch(self, reply: dict, ids: list) -> list:
        bench_model.save_job({'name': 'batches/1', 'submitted': '2026-12-14T10:00:00Z', 'state': None})
        out = Path(self.dir.name) / 'out.jsonl'
        with mock.patch.object(bench_model, 'get', return_value=reply), mock.patch.object(bench_model, 'question_ids', return_value=ids), \
                mock.patch.object(bench_model, 'OUT_FILE', str(out)), mock.patch.object(bench_model, 'ROOT', '/'):
            bench_model.fetch(PILOT)
        return [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []

    def test_fences_junk_missing_and_duplicate(self) -> None:
        row = {g: {} for g in bench_model.GROUPS}
        text = '```json\n%s\nnot json\n{"no": 1}\n%s\n%s\n{"q": "zzz"}\n```' % (
            json.dumps(dict(row, q='a', extra=1)), json.dumps(dict(row, q='a')), json.dumps(dict(row, q='b')))
        rows = self.run_fetch(self.reply([text]), ['a', 'b', 'c'])
        self.assertEqual([r['q'] for r in rows], ['a', 'b'])
        self.assertNotIn('extra', rows[0])
        entry = json.loads(Path(llm.COST.path).read_text().splitlines()[0])
        self.assertTrue(entry['batch'])
        self.assertEqual(entry['input'], 1000)
        self.assertEqual(entry['output'], 250)
        self.assertAlmostEqual(entry['usd'], (1000 * 0.125 + 250 * 0.75) / 1e6)
        self.assertEqual(bench_model.load_job()['state'], 'SUCCEEDED')

    def test_chunks_merge_in_question_order_and_sum(self) -> None:
        row = {g: {} for g in bench_model.GROUPS}
        texts = [json.dumps(dict(row, q='c')) + '\n' + json.dumps(dict(row, q='a')), json.dumps(dict(row, q='b'))]
        with mock.patch('builtins.print') as shown:
            rows = self.run_fetch(self.reply(texts, reasons=('STOP', 'MAX_TOKENS')), ['a', 'b', 'c', 'd'])
        self.assertEqual([r['q'] for r in rows], ['a', 'b', 'c'])
        printed = '\n'.join(str(c.args[0]) for c in shown.call_args_list)
        self.assertIn('questions answered: 3 of 4', printed)
        self.assertIn('prompt tokens: 2000', printed)
        self.assertIn('chunk2: hit the output limit', printed)
        self.assertNotIn('chunk1: hit', printed)
        self.assertIn('wall time: 540 s', printed)

    def test_failed_job_writes_nothing(self) -> None:
        self.assertEqual(self.run_fetch({'metadata': {'state': 'JOB_STATE_FAILED'}, 'error': {'message': 'x'}}, ['a']), [])
        self.assertEqual(bench_model.load_job()['state'], 'FAILED')
        self.assertFalse(os.path.exists(llm.COST.path))


if __name__ == '__main__':
    unittest.main()
