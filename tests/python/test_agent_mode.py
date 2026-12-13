import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import run  # noqa: E402
from renewal import agent, batch, llm  # noqa: E402
from test_agent import SCRATCH  # noqa: E402

PILOT = str(ROOT / 'challenge' / 'data' / '1000' / 'renewal')
EXPECTED = (ROOT / 'out' / 'pilot.jsonl').read_text(encoding='utf-8')


def call_every(requests, turn, skip=lambda n: False, wrong=False):
    """A scripted model: calls answer in turn 1, then repeats one fact (or a wrong figure) in turn 2."""
    out = []
    for n, r in enumerate(requests):
        if turn == 1:
            out.append({'key': r['key'], 'call': None if skip(n) else r['key'], 'text': 'I cannot say.' if skip(n) else '', 'raw': None,
                        'input': 10, 'output': 2, 'usd': 0.001})
            continue
        found = json.loads(r['result'])['facts']
        text = 'The current annual charge is INR 99,999.' if wrong else (found[0] if found else 'Nothing to show.')
        out.append({'key': r['key'], 'call': None, 'text': text, 'raw': None, 'input': 30, 'output': 8, 'usd': 0.002})
    return out


class AgentMode(unittest.TestCase):
    def setUp(self) -> None:
        SCRATCH.mkdir(exist_ok=True)
        self.replies = SCRATCH / 'agent-mode-replies.jsonl'
        self.addCleanup(lambda: self.replies.unlink() if self.replies.exists() else None)
        env = mock.patch.dict(os.environ, {'RENEWAL_HOME': str(SCRATCH / 'agent-mode-home')})
        env.start()
        self.addCleanup(env.stop)

    def run_main(self, fake) -> tuple:
        out, err = io.StringIO(), io.StringIO()
        argv = ['run.py', PILOT, '--agent', '--replies', str(self.replies)]
        with mock.patch.object(agent, 'complete', fake), mock.patch.object(sys, 'argv', argv), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            run.main()
        rows = [json.loads(line) for line in self.replies.read_text(encoding='utf-8').splitlines()]
        return out.getvalue(), err.getvalue(), rows

    def test_every_question_calls_the_tool_and_output_is_identical(self) -> None:
        out, err, rows = self.run_main(call_every)
        self.assertEqual(out, EXPECTED)
        self.assertEqual(len(rows), 121)
        self.assertTrue(all(r['called'] for r in rows))
        self.assertEqual(sum(r['blocked'] for r in rows), 0)
        self.assertIn('242 model calls, tool called for 121 of 121 questions, 0 replies blocked, 4840 input and 1210 output tokens', err)

    def test_skipped_tool_still_gives_the_same_output_and_counts_the_miss(self) -> None:
        out, err, rows = self.run_main(lambda r, t: call_every(r, t, skip=lambda n: n % 3 == 0))
        self.assertEqual(out, EXPECTED)
        missed = [r for r in rows if not r['called']]
        self.assertEqual(len(missed), 41)
        self.assertIn('tool called for 80 of 121 questions', err)
        self.assertIn('201 model calls', err)

    def test_wrong_figure_is_blocked_and_replaced_by_the_facts(self) -> None:
        out, err, rows = self.run_main(lambda r, t: call_every(r, t, wrong=True))
        self.assertEqual(out, EXPECTED)
        self.assertEqual(sum(r['blocked'] for r in rows), 121)
        self.assertIn('121 replies blocked', err)
        self.assertNotIn('99,999', ''.join(r['shown'] for r in rows))
        self.assertTrue(all('99,999' in r['reply'] for r in rows))

    def test_flag_parsing(self) -> None:
        self.assertEqual(run.parse([PILOT])[3:], (False, False, run.REPLIES))
        with self.assertRaises(SystemExit):
            run.parse([PILOT, '--replies', 'x'])
        with self.assertRaises(SystemExit):
            run.parse([PILOT, '--agent', '--baseline'])


class Batch(unittest.TestCase):
    def setUp(self) -> None:
        SCRATCH.mkdir(exist_ok=True)
        self.home = SCRATCH / 'agent-batch-home'
        self.home.mkdir(exist_ok=True)
        for name in ('agent-turn1.json', 'cost.jsonl'):
            (self.home / name).unlink() if (self.home / name).exists() else None
        patches = [mock.patch.dict(os.environ, {'RENEWAL_HOME': str(self.home), 'GEMINI_API_KEY': 'k'}),
                   mock.patch.object(llm, 'COST', llm.CostLog(str(self.home / 'cost.jsonl')))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.requests = [{'key': 'a', 'prompt': 'p', 'raw': None, 'result': None}]

    def done(self) -> dict:
        part = {'functionCall': {'name': 'answer', 'args': {'question': 'a'}}, 'thoughtSignature': 's'}
        item = {'metadata': {'key': 'a'}, 'response': {'candidates': [{'content': {'parts': [part]}}],
                                                       'usageMetadata': {'promptTokenCount': 100, 'candidatesTokenCount': 10}}}
        return {'metadata': {'state': 'BATCH_STATE_SUCCEEDED'}, 'response': {'inlinedResponses': {'inlinedResponses': [item]}}}

    def test_submit_once_then_fetch_and_log_cost_once(self) -> None:
        with mock.patch.object(batch, 'post', return_value={'name': 'batches/1'}) as post, mock.patch.object(batch, 'get', return_value=self.done()):
            first = batch.complete(self.requests, 1)
            again = batch.complete(self.requests, 1)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(first, again)
        self.assertEqual(first[0]['call'], 'a')
        self.assertEqual(first[0]['raw'][0]['thoughtSignature'], 's')
        self.assertAlmostEqual(first[0]['usd'], (100 * 0.125 + 10 * 0.75) / 1e6)
        self.assertEqual(len((self.home / 'cost.jsonl').read_text().splitlines()), 1)

    def test_daily_cap_blocks_submit(self) -> None:
        with mock.patch.dict(os.environ, {'RENEWAL_DAILY_USD': '0'}), mock.patch.object(batch, 'post') as post:
            with self.assertRaises(llm.LLMError):
                batch.complete(self.requests, 1)
        post.assert_not_called()

    def test_turn_two_body_replays_the_call_and_answers_it(self) -> None:
        body = batch.body_of(dict(self.requests[0], result='{"answer": {}, "facts": []}'), 2)
        self.assertEqual([c['role'] for c in body['contents']], ['user', 'model', 'user'])
        self.assertEqual(body['contents'][2]['parts'][0]['functionResponse']['name'], 'answer')
        self.assertEqual(body['tools'][0]['functionDeclarations'][0]['name'], 'answer')


if __name__ == '__main__':
    unittest.main()
