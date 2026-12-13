"""Agent mode: every question goes through a model loop of one `answer` tool call and one plain reply.
The printed answer always comes from the tool result, so it matches plain run.py; the model's reply is only checked and saved."""
from __future__ import annotations

import json
import os
import shutil
from collections import namedtuple

from . import batch, facts, guard, llm, tools
from .engine import stream
from .fmt import clock_of
from .live import open_state

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, List, Optional, Tuple

    Request = Dict[str, Any]
    Reply = Dict[str, Any]

Summary = namedtuple('Summary', 'calls tool_calls total blocked tokens_in tokens_out usd')
FIRST = ('Call the answer tool with the question ID to get the computed result, then reply. '
         'The tool returns the five answer groups and the fact lines for this question.')

complete: Callable[[List[Request], int], List[Reply]] = batch.complete


def read_questions(folder: str) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    with open(os.path.join(folder, 'questions.jsonl'), encoding='utf-8') as source:
        for line in source:
            if line.strip():
                row = json.loads(line)
                out.setdefault(row['id'], row)
    return out


def prompt_of(row: Dict[str, Any]) -> str:
    return '\n\n'.join([llm.INSTRUCTIONS, FIRST, 'Question ID: %s\nAsker: %s\nOrganisation: %s\nTask: %s\nTime: %s' % (
        row['id'], row['viewer'], row['org'], row['task'], clock_of(row['at'])), 'Question: ' + row['text']])


class Agent:
    """The tool and the guard over one opened folder."""

    def __init__(self, folder: str) -> None:
        self.folder = folder
        self.lines: Dict[str, str] = {}
        order: List[str] = []
        stream(folder, order.append)
        for line in order:
            self.lines[json.loads(line)['q']] = line
        self.order = order
        self.questions = read_questions(folder)
        self.overlay = os.path.join(llm.state_dir(), 'agent-overlay')
        shutil.rmtree(self.overlay, ignore_errors=True)
        os.makedirs(self.overlay)
        self.state = open_state(folder, self.overlay)
        self.staff: Dict[str, List[str]] = {}

    def close(self) -> None:
        self.state.close()
        shutil.rmtree(self.overlay, ignore_errors=True)

    def ctx(self, qid: str) -> tools.Ctx:
        row = self.questions[qid]
        return tools.Ctx(self.state, row['org'], row['viewer'], row['task'], row['at'])

    def answer(self, qid: str) -> str:
        """The answer tool: the same serialized line run.py prints, with the fact lines the reply may repeat."""
        results = tools.run_all(self.ctx(qid), [])
        return json.dumps({'answer': json.loads(self.lines[qid]), 'facts': facts.lines(facts.build(results))})

    def check(self, qid: str, text: str) -> Tuple[str, bool]:
        """The /chat guard: the text, or the plain facts when it fails."""
        ctx = self.ctx(qid)
        if ctx.org not in self.staff:
            self.staff[ctx.org] = tools.staff_names(ctx)
        shown, passed, _ = guard.guard(text, tools.run_all(ctx, []), self.questions[qid]['text'], self.staff[ctx.org])
        return shown, passed


def requests_of(agent: Agent) -> List[Request]:
    return [{'key': q, 'prompt': prompt_of(agent.questions[q]), 'raw': None, 'result': None} for q in agent.lines]


def followups_of(agent: Agent, first: List[Request], replies: List[Reply]) -> List[Request]:
    return [dict(r, raw=p.get('raw'), result=agent.answer(r['key'])) for r, p in zip(first, replies) if p.get('call') == r['key']]


def run_agent(folder: str, emit: Callable[[str], None], replies_path: str) -> Summary:
    agent = Agent(folder)
    try:
        first = requests_of(agent)
        one = complete(first, 1)
        second = followups_of(agent, first, one)
        two = {p['key']: p for p in complete(second, 2)} if second else {}
        rows, blocked, calls = [], 0, len(first) + len(second)
        tokens_in = tokens_out = 0
        spent = 0.0
        for request, reply in zip(first, one):
            qid = request['key']
            called = qid in two
            final = two[qid] if called else reply
            used = [reply, two[qid]] if called else [reply]
            shown, passed = agent.check(qid, final['text'])
            blocked += not passed
            tokens_in += sum(u['input'] for u in used)
            tokens_out += sum(u['output'] for u in used)
            spent += sum(u['usd'] for u in used)
            rows.append({'q': qid, 'called': called, 'reply': final['text'], 'blocked': not passed, 'shown': shown,
                         'input': sum(u['input'] for u in used), 'output': sum(u['output'] for u in used)})
        os.makedirs(os.path.dirname(os.path.abspath(replies_path)), exist_ok=True)
        with open(replies_path, 'w', encoding='utf-8') as out:
            out.write(''.join(json.dumps(row) + '\n' for row in rows))
        for line in agent.order:
            emit(line)
        return Summary(calls, len(two), len(first), blocked, tokens_in, tokens_out, spent)
    finally:
        agent.close()


def count_agent(folder: str, say: Callable[[str], None]) -> None:
    """Projected cost of an agent run: countTokens for both turns, a guess for the output; nothing is generated."""
    agent = Agent(folder)
    try:
        first = requests_of(agent)
        second = [dict(r, result=agent.answer(r['key'])) for r in first]
    finally:
        agent.close()
    one = batch.count_tokens([batch.body_of(r, 1) for r in first])
    two = batch.count_tokens([batch.body_of(r, 2) for r in second])
    out_one, out_two = batch.OUTPUT_GUESS[1] * len(first), batch.OUTPUT_GUESS[2] * len(second)
    say('questions: %d\nturn 1: %d input tokens, about %d output tokens\nturn 2: %d input tokens, about %d output tokens' % (len(first), one, out_one, two, out_two))
    say('model: %s at Batch prices (half of %s)\nprojected cost: $%.4f' % (batch.MODEL, json.dumps(llm.prices()[batch.MODEL]), batch.usd(one + two, out_one + out_two)))
