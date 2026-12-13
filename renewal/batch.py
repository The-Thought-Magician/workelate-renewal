"""Gemini Batch back end for agent mode: one job per turn, state saved so a re-run fetches instead of resubmitting."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone

from . import llm

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, List, Optional

    Body = Dict[str, Any]
    Request = Dict[str, Any]
    Reply = Dict[str, Any]

MODEL = llm.GEMINI
API = 'https://generativelanguage.googleapis.com/v1beta/'
FINAL = ('SUCCEEDED', 'FAILED', 'CANCELLED', 'EXPIRED')
JOB_LIMIT = 1000
POLL_SECONDS = 20
OUTPUT_GUESS = {1: 60, 2: 300}
TOOL = 'answer'
DECLARATION = {'functionDeclarations': [{
    'name': TOOL,
    'description': 'Returns the computed result for one question: the five answer groups and the fact lines. Pass the question ID.',
    'parameters': {'type': 'object', 'properties': {'question': {'type': 'string', 'description': 'The question ID.'}}, 'required': ['question']}}]}


def key() -> str:
    llm.load_env()
    value = os.environ.get('GEMINI_API_KEY')
    if not value:
        raise llm.LLMError('GEMINI_API_KEY is not set')
    return value


def post(path: str, body: Body) -> Body:
    return llm.post_json(API + path, {'x-goog-api-key': key()}, body)


def get(path: str) -> Body:
    import ssl
    import urllib.request
    request = urllib.request.Request(API + path, headers={'x-goog-api-key': key()})
    with urllib.request.urlopen(request, timeout=llm.TIMEOUT, context=ssl.create_default_context()) as reply:
        return json.loads(reply.read().decode('utf-8'))


def body_of(request: Request, turn: int) -> Body:
    """The Gemini generateContent body: turn 1 is the prompt, turn 2 adds the model's call and the function response."""
    contents: List[Body] = [{'role': 'user', 'parts': [{'text': request['prompt']}]}]
    if turn == 2:
        call = request.get('raw') or [{'functionCall': {'name': TOOL, 'args': {'question': request['key']}}}]
        contents.append({'role': 'model', 'parts': call})
        contents.append({'role': 'user', 'parts': [{'functionResponse': {'name': TOOL, 'response': json.loads(request['result'])}}]})
    body: Body = {'contents': contents, 'tools': [DECLARATION], 'generationConfig': {'maxOutputTokens': llm.MAX_OUTPUT}}
    if turn == 2:
        body['toolConfig'] = {'functionCallingConfig': {'mode': 'NONE'}}
    return body


def rate() -> Dict[str, float]:
    price = llm.prices()[MODEL]
    return {'input': price['input'] / 2, 'output': price['output'] / 2}


def usd(tokens_in: int, tokens_out: int) -> float:
    return (tokens_in * rate()['input'] + tokens_out * rate()['output']) / 1e6


def count_tokens(bodies: List[Body]) -> int:
    """Input tokens of the bodies from the free countTokens endpoint."""
    return sum(int(post('models/%s:countTokens' % MODEL, {'generateContentRequest': dict(b, model='models/' + MODEL)})['totalTokens']) for b in bodies)


def projected(requests: List[Request], turn: int, tokens_in: Optional[int] = None) -> float:
    guess = tokens_in if tokens_in is not None else sum(len(json.dumps(body_of(r, turn))) // 3 for r in requests)
    return usd(guess, OUTPUT_GUESS[turn] * len(requests))


def now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def state_path(turn: int) -> str:
    return os.path.join(llm.state_dir(), 'agent-turn%d.json' % turn)


def load_state(turn: int, digest: str) -> Optional[Body]:
    if not os.path.exists(state_path(turn)):
        return None
    with open(state_path(turn), encoding='utf-8') as source:
        saved = json.load(source)
    return saved if saved.get('digest') == digest else None


def save_state(turn: int, saved: Body) -> None:
    with open(state_path(turn), 'w', encoding='utf-8') as out:
        json.dump(saved, out)


def state_of(reply: Body) -> str:
    raw = (reply.get('metadata') or {}).get('state') or reply.get('state') or ''
    return raw.split('_')[-1]


def inlined(reply: Body) -> List[Body]:
    box = reply.get('response') or reply.get('dest') or {}
    items = box.get('inlinedResponses', [])
    return items.get('inlinedResponses', []) if isinstance(items, dict) else items


def submit(requests: List[Request], turn: int, digest: str) -> Body:
    """One Batch job per JOB_LIMIT requests; the daily cap is checked first."""
    cap = float(os.environ.get('RENEWAL_DAILY_USD', '1.0'))
    if llm.COST.spent_today() + projected(requests, turn) > cap:
        raise llm.LLMError('the daily cap of $%.2f would be passed' % cap)
    jobs = []
    for start in range(0, len(requests), JOB_LIMIT):
        chunk = requests[start:start + JOB_LIMIT]
        items = [{'request': body_of(r, turn), 'metadata': {'key': r['key']}} for r in chunk]
        reply = post('models/%s:batchGenerateContent' % MODEL,
                     {'batch': {'display_name': 'renewal-agent-turn%d-%d' % (turn, start // JOB_LIMIT + 1), 'input_config': {'requests': {'requests': items}}}})
        jobs.append({'name': reply['name'], 'state': None})
    saved = {'digest': digest, 'jobs': jobs, 'logged': False}
    save_state(turn, saved)
    return saved


def wait(saved: Body, turn: int) -> List[Body]:
    """Every job's final reply; the state is saved after each look so Ctrl-C loses nothing."""
    replies = []
    for job in saved['jobs']:
        while True:
            reply = get(job['name'])
            job['state'] = state_of(reply)
            save_state(turn, saved)
            if job['state'] in FINAL:
                break
            print('agent: turn %d job %s is %s' % (turn, job['name'], job['state'] or 'pending'), file=sys.stderr)
            time.sleep(POLL_SECONDS)
        if job['state'] != 'SUCCEEDED':
            raise llm.LLMError('job %s ended %s' % (job['name'], job['state']))
        replies.append(reply)
    return replies


def reply_of(item: Body) -> Reply:
    out: Reply = {'key': (item.get('metadata') or {}).get('key'), 'call': None, 'text': '', 'raw': None, 'input': 0, 'output': 0, 'usd': 0.0}
    if item.get('error') or 'response' not in item:
        return out
    response = item['response']
    parts = [p for p in ((response.get('candidates') or [{}])[0].get('content') or {}).get('parts', []) if not p.get('thought')]
    calls = [p['functionCall'] for p in parts if 'functionCall' in p and p['functionCall'].get('name') == TOOL]
    meta = response.get('usageMetadata', {})
    out.update(call=(calls[0].get('args') or {}).get('question') if calls else None, text=''.join(p.get('text', '') for p in parts).strip(),
               raw=parts or None, input=int(meta.get('promptTokenCount', 0)), output=int(meta.get('candidatesTokenCount', 0)) + int(meta.get('thoughtsTokenCount', 0)))
    out['usd'] = usd(out['input'], out['output'])
    return out


def complete(requests: List[Request], turn: int) -> List[Reply]:
    """The seam: one reply per request, from a Batch job that is submitted once and fetched on every re-run."""
    digest = hashlib.sha256(json.dumps([body_of(r, turn) for r in requests], sort_keys=True).encode()).hexdigest()
    saved = load_state(turn, digest) or submit(requests, turn, digest)
    found: Dict[str, Reply] = {}
    for reply in wait(saved, turn):
        for item in inlined(reply):
            found[(item.get('metadata') or {}).get('key')] = reply_of(item)
    out = [found.get(r['key']) or reply_of({'metadata': {'key': r['key']}}) for r in requests]
    if not saved['logged']:
        llm.COST.append({'t': now(), 'backend': 'gemini', 'model': MODEL, 'input': sum(r['input'] for r in out), 'output': sum(r['output'] for r in out),
                         'usd': sum(r['usd'] for r in out), 'cached': 'no', 'error': 'no', 'batch': True})
        saved['logged'] = True
        save_state(turn, saved)
    return out
