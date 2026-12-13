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
        prompt = bench_model.build_prompt(PILOT, EXAMPLES)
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


class Submit(Home):
    def test_second_job_refused(self) -> None:
        calls = []
        with mock.patch.object(bench_model, 'example_lines', return_value=EXAMPLES), \
                mock.patch.object(bench_model, 'post', side_effect=lambda p, b: calls.append(p) or {'name': 'batches/1'}):
            bench_model.submit(PILOT)
            with self.assertRaises(SystemExit):
                bench_model.submit(PILOT)
            self.assertEqual(calls, ['models/%s:batchGenerateContent' % bench_model.MODEL])
            job = bench_model.load_job()
            job['state'] = 'SUCCEEDED'
            bench_model.save_job(job)
            bench_model.submit(PILOT)
            self.assertEqual(len(calls), 2)


class Fetch(Home):
    def reply(self, text: str, state: str = 'JOB_STATE_SUCCEEDED') -> dict:
        return {'name': 'batches/1', 'metadata': {'state': state, 'endTime': '2026-12-14T10:10:00Z'},
                'response': {'inlinedResponses': {'inlinedResponses': [{'response': {
                    'candidates': [{'content': {'parts': [{'text': text}]}}],
                    'usageMetadata': {'promptTokenCount': 1000, 'candidatesTokenCount': 200, 'thoughtsTokenCount': 50}}}]}}}

    def run_fetch(self, reply: dict, ids: set) -> list:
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
        rows = self.run_fetch(self.reply(text), {'a', 'b', 'c'})
        self.assertEqual([r['q'] for r in rows], ['a', 'b'])
        self.assertNotIn('extra', rows[0])
        entry = json.loads(Path(llm.COST.path).read_text().splitlines()[0])
        self.assertTrue(entry['batch'])
        self.assertEqual(entry['input'], 1000)
        self.assertEqual(entry['output'], 250)
        self.assertAlmostEqual(entry['usd'], (1000 * 0.125 + 250 * 0.75) / 1e6)
        self.assertEqual(bench_model.load_job()['state'], 'SUCCEEDED')

    def test_failed_job_writes_nothing(self) -> None:
        self.assertEqual(self.run_fetch({'metadata': {'state': 'JOB_STATE_FAILED'}, 'error': {'message': 'x'}}, {'a'}), [])
        self.assertEqual(bench_model.load_job()['state'], 'FAILED')
        self.assertFalse(os.path.exists(llm.COST.path))


if __name__ == '__main__':
    unittest.main()
