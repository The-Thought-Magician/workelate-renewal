"""One explain() over three back ends, with a cost log and a replay cache. Keys come from the environment only."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from collections import OrderedDict
from datetime import datetime, timezone

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Optional, Tuple

    Usage = Dict[str, Any]
    Raw = Tuple[str, int, int]

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent'
ANTHROPIC_URL = 'https://api.anthropic.com/v1/messages'
GEMINI = 'gemini-3.1-flash-lite'
HAIKU = 'claude-haiku-5-5'
TIMEOUT = 30
MAX_OUTPUT = 700
CACHE_CAP = 256
INSTRUCTIONS = ('Explain the result below to the person asking, in plain words and a few short sentences. '
                'Use only the facts, record IDs and numbers in the tool results. Cite record IDs exactly as given. '
                'Do not approve, sign or book anything and do not state any amount or percentage that is not in the results. '
                'Never write a draft or message; the drafts in the results are fixed templates.')


class LLMError(Exception):
    """Every back end failed."""


def state_dir() -> str:
    path = os.environ.get('RENEWAL_HOME') or os.path.join(ROOT, 'scratch')
    os.makedirs(path, exist_ok=True)
    return path


def load_env() -> None:
    """Fill missing variables from the repo's git-ignored .env; values are never printed."""
    path = os.path.join(ROOT, '.env')
    if not os.path.exists(path):
        return
    with open(path, encoding='utf-8') as lines:
        for line in lines:
            name, sep, value = line.strip().partition('=')
            if sep and name and not name.startswith('#') and name not in os.environ:
                os.environ[name] = value.strip().strip('"\'')


def prices() -> Dict[str, Dict[str, float]]:
    with open(os.path.join(HERE, 'models.json'), encoding='utf-8') as source:
        return json.load(source)


def render(parts: Dict[str, Any]) -> str:
    """One user turn: all instructions go in the user turn, with no system instruction."""
    return '\n\n'.join([parts.get('instructions') or INSTRUCTIONS,
                        'Question clock: ' + str(parts.get('clock')),
                        'Earlier questions: ' + json.dumps(parts.get('history') or []),
                        'Tool results (JSON): ' + json.dumps(parts.get('answer'), sort_keys=True, ensure_ascii=False),
                        'Question: ' + str(parts.get('user'))])


def post_json(url: str, headers: Dict[str, str], body: Dict[str, Any]) -> Dict[str, Any]:
    import ssl
    import urllib.request
    request = urllib.request.Request(url, json.dumps(body).encode(), dict(headers, **{'content-type': 'application/json'}), method='POST')
    with urllib.request.urlopen(request, timeout=TIMEOUT, context=ssl.create_default_context()) as reply:
        return json.loads(reply.read().decode('utf-8'))


def gemini(model: str, prompt: str) -> Raw:
    key = os.environ.get('GEMINI_API_KEY')
    if not key:
        raise LLMError('GEMINI_API_KEY is not set')
    data = post_json(GEMINI_URL % model, {'x-goog-api-key': key},
                     {'contents': [{'role': 'user', 'parts': [{'text': prompt}]}], 'generationConfig': {'maxOutputTokens': MAX_OUTPUT}})
    parts = data['candidates'][0]['content']['parts']
    text = ''.join(p.get('text', '') for p in parts if not p.get('thought'))
    meta = data.get('usageMetadata', {})
    return text.strip(), int(meta.get('promptTokenCount', 0)), int(meta.get('candidatesTokenCount', 0)) + int(meta.get('thoughtsTokenCount', 0))


def anthropic(model: str, prompt: str) -> Raw:
    key = os.environ.get('ANTHROPIC_API_KEY')
    if not key:
        raise LLMError('ANTHROPIC_API_KEY is not set')
    data = post_json(ANTHROPIC_URL, {'x-api-key': key, 'anthropic-version': '2023-06-01'},
                     {'model': model, 'max_tokens': MAX_OUTPUT, 'messages': [{'role': 'user', 'content': prompt}]})
    text = ''.join(b.get('text', '') for b in data['content'] if b.get('type') == 'text')
    return text.strip(), int(data['usage']['input_tokens']), int(data['usage']['output_tokens'])


def claude_cli(model: str, prompt: str) -> Raw:
    config = os.path.join(state_dir(), 'empty-mcp.json')
    with open(config, 'w', encoding='utf-8') as out:
        out.write('{"mcpServers": {}}')
    dropped = ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'GEMINI_API_KEY')
    env = {name: value for name, value in os.environ.items() if name not in dropped}
    system = 'Explain only the given results. Never write drafts or messages. Cite only the record IDs given.'
    done = subprocess.run(['claude', '-p', '--system-prompt', system, '--model', 'haiku', '--tools', '', '--strict-mcp-config', '--mcp-config', config,
                           '--no-session-persistence', '--output-format', 'json'],
                          input=prompt, capture_output=True, text=True, timeout=120, check=True, env=env, cwd=state_dir())
    data = json.loads(done.stdout)
    usage = data.get('usage', {})
    return str(data['result']).strip(), int(usage.get('input_tokens', 0)), int(usage.get('output_tokens', 0))


class Lru:
    """Bounded in-memory cache with an optional one-file-per-key disk copy."""

    def __init__(self, cap: int = CACHE_CAP, directory: Optional[str] = None) -> None:
        self.cap, self.directory = cap, directory
        self.items: 'OrderedDict[str, Tuple[str, Usage]]' = OrderedDict()

    def path(self, key: str) -> str:
        return os.path.join(self.directory or '', key + '.json')

    def get(self, key: str) -> Optional[Tuple[str, Usage]]:
        if key in self.items:
            self.items.move_to_end(key)
            return self.items[key]
        if self.directory and os.path.exists(self.path(key)):
            with open(self.path(key), encoding='utf-8') as source:
                saved = json.load(source)
            self.put(key, saved['text'], saved['usage'], disk=False)
            return self.items[key]
        return None

    def put(self, key: str, text: str, usage: Usage, disk: bool = True) -> None:
        self.items[key] = (text, usage)
        self.items.move_to_end(key)
        while len(self.items) > self.cap:
            self.items.popitem(last=False)
        if disk and self.directory:
            os.makedirs(self.directory, exist_ok=True)
            with open(self.path(key), 'w', encoding='utf-8') as out:
                json.dump({'text': text, 'usage': usage}, out)


class CostLog:
    """Append-only JSON lines; today's spend is read once per UTC day, then kept up to date."""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or os.path.join(state_dir(), 'cost.jsonl')
        self.day = ''
        self.total = 0.0

    def append(self, entry: Dict[str, Any]) -> None:
        with open(self.path, 'a', encoding='utf-8') as out:
            out.write(json.dumps(entry) + '\n')
        if entry['t'][:10] == self.today():
            self.total += entry['usd']

    def today(self) -> str:
        return datetime.now(timezone.utc).strftime('%Y-%m-%d')

    def spent_today(self) -> float:
        today = self.today()
        if self.day != today:
            self.day, self.total = today, 0.0
            if os.path.exists(self.path):
                with open(self.path, encoding='utf-8') as lines:
                    for line in lines:
                        if line.startswith('{"t": "' + today):
                            self.total += json.loads(line)['usd']
        return self.total


CACHE = Lru()
COST = CostLog()
BACKENDS: Dict[str, Callable[[str], Tuple[str, str, int, int]]] = {}


def cache_key(parts: Dict[str, Any]) -> str:
    material = json.dumps([parts.get('clock'), parts.get('answer'), parts.get('user')], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(material.encode()).hexdigest()


def gemini_back_end(prompt: str) -> Tuple[str, str, int, int]:
    text, tokens_in, tokens_out = gemini(GEMINI, prompt)
    return GEMINI, text, tokens_in, tokens_out


def anthropic_back_end(prompt: str) -> Tuple[str, str, int, int]:
    text, tokens_in, tokens_out = anthropic(HAIKU, prompt)
    return HAIKU, text, tokens_in, tokens_out


def claude_cli_back_end(prompt: str) -> Tuple[str, str, int, int]:
    text, tokens_in, tokens_out = claude_cli('haiku', prompt)
    return 'claude_cli', text, tokens_in, tokens_out


BACKENDS.update({
    'gemini': gemini_back_end,
    'anthropic': anthropic_back_end,
    'claude_cli': claude_cli_back_end,
})


def explain(parts: Dict[str, Any]) -> Tuple[str, Usage]:
    """Text for tool results already computed by our code, and its usage; a repeat costs no call."""
    key = cache_key(parts)
    backend = os.environ.get('RENEWAL_LLM', 'gemini')
    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    hit = CACHE.get(key)
    if hit is not None:
        usage = {'backend': backend, 'model': hit[1].get('model'), 'input_tokens': 0, 'output_tokens': 0, 'usd': 0.0, 'cached': True, 'error': False}
        COST.append(dict(usage_log(usage), t=now))
        return hit[0], usage
    if backend not in BACKENDS:
        raise LLMError('unknown back end: ' + backend)
    load_env()
    import urllib.error
    try:
        model, text, tokens_in, tokens_out = BACKENDS[backend](render(parts))
    except (LLMError, urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as error:
        COST.append(dict(usage_log({'backend': backend, 'model': None, 'input_tokens': 0, 'output_tokens': 0, 'usd': 0.0,
                                    'cached': False, 'error': True}), t=now))
        raise LLMError(type(error).__name__) from None
    rate = prices().get(model, {'input': 0, 'output': 0})
    usd = (tokens_in * rate['input'] + tokens_out * rate['output']) / 1e6
    usage = {'backend': backend, 'model': model, 'input_tokens': tokens_in, 'output_tokens': tokens_out, 'usd': usd, 'cached': False, 'error': False}
    CACHE.put(key, text, usage)
    COST.append(dict(usage_log(usage), t=now))
    return text, usage


def usage_log(usage: Usage) -> Dict[str, Any]:
    return {'t': '', 'backend': usage['backend'], 'model': usage['model'], 'input': usage['input_tokens'],
            'output': usage['output_tokens'], 'usd': usage['usd'], 'cached': 'yes' if usage['cached'] else 'no',
            'error': 'yes' if usage['error'] else 'no'}
