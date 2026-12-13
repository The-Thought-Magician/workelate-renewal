from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Tuple
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from renewal import facts, guard, llm, tools  # noqa: E402
from tests.test_agent import Scratch  # noqa: E402

DROPPED = ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'GEMINI_API_KEY')
SYSTEM = 'Explain only the given results. Never write drafts or messages. Cite only the record IDs given.'


def run_claude_for_test(prompt: str, scratch: str) -> Tuple[str, int, int]:
    """Test helper: runs `claude -p` on the subscription, never an API key and never --bare."""
    config = os.path.join(scratch, 'empty-mcp.json')
    with open(config, 'w', encoding='utf-8') as out:
        out.write('{"mcpServers": {}}')
    env = {name: value for name, value in os.environ.items() if name not in DROPPED}
    done = subprocess.run(['claude', '-p', '--model', 'haiku', '--tools', '', '--strict-mcp-config', '--mcp-config', config,
                           '--no-session-persistence', '--output-format', 'json', '--system-prompt', SYSTEM],
                          input=prompt, capture_output=True, text=True, timeout=120, check=True, env=env, cwd=scratch)
    data = json.loads(done.stdout)
    usage = data.get('usage', {})
    return str(data['result']).strip(), int(usage.get('input_tokens', 0)), int(usage.get('output_tokens', 0))


class ClaudeHelperTests(Scratch):
    def test_run_has_no_bare_and_no_api_key(self) -> None:
        reply = mock.Mock(stdout=json.dumps({'result': ' ok ', 'usage': {'input_tokens': 3, 'output_tokens': 2}}))
        env = {'ANTHROPIC_API_KEY': 'sk-test', 'ANTHROPIC_AUTH_TOKEN': 'token', 'GEMINI_API_KEY': 'key', 'KEEP': '1'}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(subprocess, 'run', return_value=reply) as run:
            result = run_claude_for_test('prompt', str(self.dir))
        args, kwargs = run.call_args
        self.assertNotIn('--bare', args[0])
        self.assertIn('--system-prompt', args[0])
        for name in DROPPED:
            self.assertNotIn(name, kwargs['env'])
        self.assertEqual(kwargs['env']['KEEP'], '1')
        self.assertEqual(kwargs['cwd'], str(self.dir))
        self.assertEqual(result, ('ok', 3, 2))


@unittest.skipUnless(os.environ.get('RENEWAL_LIVE') == '1', 'set RENEWAL_LIVE=1 for the live smoke test')
class LiveSmoke(Scratch):
    def test_explains_and_replay_is_free(self) -> None:
        def back_end(prompt: str) -> Tuple[str, str, int, int]:
            text, tokens_in, tokens_out = run_claude_for_test(prompt, str(self.dir))
            return 'haiku', text, tokens_in, tokens_out

        with mock.patch.dict(llm.BACKENDS, {'live': back_end}), mock.patch.dict(os.environ, {'RENEWAL_LLM': 'live', 'RENEWAL_HOME': str(self.dir)}), \
                mock.patch.object(llm, 'CACHE', llm.Lru()), mock.patch.object(llm, 'COST', llm.CostLog(str(self.dir / 'cost.jsonl'))):
            ctx = self.ctx()
            results = tools.run_all(ctx, [])
            parts = {'clock': ctx.at, 'facts': facts.lines(facts.build(results)), 'user': 'Are the buses booked?', 'history': []}
            text, usage = llm.explain(parts)
            shown, _, _ = guard.guard(text, results)
            self.assertTrue(shown)
            self.assertFalse(usage['cached'])
            self.assertTrue(llm.explain(parts)[1]['cached'])


if __name__ == '__main__':
    unittest.main()
