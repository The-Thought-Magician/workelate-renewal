from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Dict, List, Tuple
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import run  # noqa: E402
from renewal import agent  # noqa: E402
from test_live_claude import run_claude_for_test  # noqa: E402

PILOT = str(ROOT / 'challenge' / 'data' / '1000' / 'renewal')
SCRATCH = ROOT / 'scratch'
PARALLEL = int(os.environ.get("RENEWAL_PARALLEL", "4"))
CALL = re.compile(r'^CALL answer (\S+)$')
TURN_ONE = ('\n\nYou have one tool, answer, which takes the question ID.\n'
            'To use it, reply with exactly this one line and nothing else: CALL answer <question id>\n'
            'Otherwise reply with your answer directly.')
TURN_TWO = '\n\nYou replied CALL answer %s. The tool returned this result:\n%s\n\nNow write the short plain reply.'
Ask = Callable[[str, str], Tuple[str, int, int]]


def stand_in(ask: Ask, scratch: str) -> Callable[[List[dict], int], List[dict]]:
    """The agent seam backed by one text call per turn, up to PARALLEL at a time."""
    def one(request: dict, turn: int) -> dict:
        prompt = request['prompt'] + (TURN_ONE if turn == 1 else TURN_TWO % (request['key'], request['result']))
        text, tokens_in, tokens_out = ask(prompt, scratch)
        match = CALL.match(text.strip()) if turn == 1 else None
        return {'key': request['key'], 'call': match.group(1) if match else None, 'text': '' if match else text,
                'raw': None, 'input': tokens_in, 'output': tokens_out, 'usd': 0.0}

    def complete(requests: List[dict], turn: int) -> List[dict]:
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            return list(pool.map(lambda r: one(r, turn), requests))
    return complete


class StandInProtocol(unittest.TestCase):
    def test_call_line_is_parsed_and_direct_text_is_kept(self) -> None:
        replies = {1: ['CALL answer q1', 'The buses are booked.'], 2: ['Done.']}
        ask = lambda prompt, scratch: (replies[1 if 'CALL answer <question id>' in prompt else 2].pop(0), 5, 3)  # noqa: E731
        complete = stand_in(ask, '.')
        one = complete([{'key': 'q1', 'prompt': 'p', 'raw': None, 'result': None}], 1)
        self.assertEqual(one[0]['call'], 'q1')
        miss = stand_in(lambda prompt, scratch: ('The buses are booked.', 5, 3), '.')([{'key': 'q2', 'prompt': 'p', 'raw': None, 'result': None}], 1)
        self.assertEqual((miss[0]['call'], miss[0]['text']), (None, 'The buses are booked.'))
        two = complete([{'key': 'q1', 'prompt': 'p', 'raw': None, 'result': '{}'}], 2)
        self.assertEqual((two[0]['call'], two[0]['text']), (None, 'Done.'))


@unittest.skipUnless(os.environ.get('RENEWAL_LIVE') == '1', 'set RENEWAL_LIVE=1 for the live agent test')
class LiveAgent(unittest.TestCase):
    def test_whole_pilot_through_the_agent_loop(self) -> None:
        SCRATCH.mkdir(exist_ok=True)
        output, replies = SCRATCH / 'agent-claude-pilot.jsonl', SCRATCH / 'agent-claude-replies.jsonl'
        started = time.time()
        stats: Dict[str, int] = {}
        real = agent.run_agent

        def keep(*args):
            summary = real(*args)
            stats.update(summary._asdict())
            return summary
        with mock.patch.object(agent, 'complete', stand_in(run_claude_for_test, str(SCRATCH))), mock.patch.object(agent, 'run_agent', keep), \
                mock.patch.object(sys, 'argv', ['run.py', PILOT, '--agent', '--replies', str(replies)]), \
                mock.patch.dict(os.environ, {'RENEWAL_HOME': str(SCRATCH / 'agent-claude-home')}), output.open('w', encoding='utf-8') as out:
            with mock.patch.object(sys, 'stdout', out):
                run.main()
        wall = time.time() - started
        self.assertEqual(output.read_bytes(), (ROOT / 'out' / 'pilot.jsonl').read_bytes())
        check = subprocess.run([sys.executable, str(ROOT / 'challenge' / 'check.py'), 'renewal', '1000', str(output)], capture_output=True, text=True, timeout=300)
        self.assertEqual(check.stdout.strip().splitlines()[-1], 'PASS', check.stdout + check.stderr)
        (SCRATCH / 'agent-claude-summary.json').write_text(json.dumps({
            'calls': stats['calls'], 'tool_calls': stats['tool_calls'], 'questions': stats['total'],
            'tool_call_rate': stats['tool_calls'] / stats['total'], 'blocked': stats['blocked'], 'wall_seconds': round(wall, 1)}, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    unittest.main()
