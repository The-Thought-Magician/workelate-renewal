"""One-off comparison: a model answers every pilot question from the raw tables. python3 scripts/bench_model.py FOLDER --count|--submit|--fetch."""
import argparse
import json
import os
import subprocess
import sys
import urllib.error
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from renewal import llm  # noqa: E402

MODEL = 'gemini-3.1-flash-lite'
API = 'https://generativelanguage.googleapis.com/v1beta/'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GROUPS = ('agreement', 'price', 'approval', 'followup', 'next')
FINAL = ('SUCCEEDED', 'FAILED', 'CANCELLED', 'EXPIRED')
EXCLUDED = ('checks.jsonl',)
FOLDER_DEFAULT = os.path.join('challenge', 'data', '1000', 'renewal')
EXAMPLE_FOLDER = os.path.join('challenge', 'data', '10000', 'renewal')
OUT_FILE = os.path.join('out', 'gemini-pilot.jsonl')
PILOT_OUT = os.path.join('out', 'pilot.jsonl')
TASK = ('Answer every question in questions.jsonl from the tables below, following the guide. '
        'Output one JSON object per question per line, in question order, and nothing else: no prose, no code fences, no blank lines. '
        'Each object has exactly the keys q, agreement, price, approval, followup and next, with the same value shapes as the example lines. '
        'Use JSON null for absent data and for the five groups of a viewer without a current grant.')


def post(path: str, body: Dict[str, Any]) -> Dict[str, Any]:
    return llm.post_json(API + path, {'x-goog-api-key': key()}, body)


def get(path: str) -> Dict[str, Any]:
    import ssl
    import urllib.request
    request = urllib.request.Request(API + path, headers={'x-goog-api-key': key()})
    with urllib.request.urlopen(request, timeout=llm.TIMEOUT, context=ssl.create_default_context()) as reply:
        return json.loads(reply.read().decode('utf-8'))


def key() -> str:
    llm.load_env()
    value = os.environ.get('GEMINI_API_KEY')
    if not value:
        sys.exit('bench_model.py: GEMINI_API_KEY is not set')
    return value


def example_lines(count: int = 2) -> List[str]:
    run = subprocess.run([sys.executable, os.path.join(ROOT, 'run.py'), EXAMPLE_FOLDER], cwd=ROOT, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, universal_newlines=True, timeout=300, check=True)
    return run.stdout.splitlines()[:count]


def tables(folder: str) -> List[str]:
    return sorted(n for n in os.listdir(folder) if n.endswith('.jsonl') and n not in EXCLUDED)


def build_prompt(folder: str, examples: List[str]) -> str:
    with open(os.path.join(ROOT, 'challenge', 'GUIDE.md'), encoding='utf-8') as guide:
        parts = ['# Guide\n\n' + guide.read(), TASK, '## Format examples (from a different data set; they answer none of the questions below)\n\n' + '\n'.join(examples)]
    for name in tables(folder):
        with open(os.path.join(folder, name), encoding='utf-8') as source:
            parts.append('## ' + name + '\n\n' + source.read().rstrip('\n'))
    return '\n\n'.join(parts)


def request_body(prompt: str) -> Dict[str, Any]:
    return {'contents': [{'role': 'user', 'parts': [{'text': prompt}]}]}


def batch_rate() -> Dict[str, float]:
    rate = llm.prices()[MODEL]
    return {'input': rate['input'] / 2, 'output': rate['output'] / 2}


def usd(tokens_in: int, tokens_out: int) -> float:
    rate = batch_rate()
    return (tokens_in * rate['input'] + tokens_out * rate['output']) / 1e6


def count(folder: str) -> None:
    prompt = build_prompt(folder, example_lines())
    print('prompt characters: %d' % len(prompt))
    tokens_in = int(post('models/%s:countTokens' % MODEL, request_body(prompt))['totalTokens'])
    with open(os.path.join(ROOT, PILOT_OUT), encoding='utf-8') as source:
        tokens_out = int(len(source.read().encode('utf-8')) / 3.2)
    print('input tokens: %d\nestimated output tokens: %d\nprojected batch cost: $%.4f' % (tokens_in, tokens_out, usd(tokens_in, tokens_out)))


def job_path() -> str:
    return os.path.join(llm.state_dir(), 'model-batch.json')


def load_job() -> Optional[Dict[str, Any]]:
    if not os.path.exists(job_path()):
        return None
    with open(job_path(), encoding='utf-8') as source:
        return json.load(source)


def save_job(job: Dict[str, Any]) -> None:
    with open(job_path(), 'w', encoding='utf-8') as out:
        json.dump(job, out)


def now() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def submit(folder: str) -> None:
    job = load_job()
    if job and job.get('name') and job.get('state') not in FINAL:
        sys.exit('bench_model.py: %s is not finished (state %s); run --fetch first' % (job['name'], job.get('state') or 'unknown'))
    prompt = build_prompt(folder, example_lines())
    body = {'batch': {'display_name': 'renewal-pilot-compare', 'input_config': {'requests': {'requests': [
        {'request': dict(request_body(prompt), generation_config={'max_output_tokens': 65536, 'temperature': 0}), 'metadata': {'key': 'pilot'}}]}}}}
    started = now()
    reply = post('models/%s:batchGenerateContent' % MODEL, body)
    save_job({'name': reply['name'], 'submitted': started, 'state': None})
    print('submitted ' + reply['name'] + ' at ' + started)


def state_of(reply: Dict[str, Any]) -> str:
    raw = (reply.get('metadata') or {}).get('state') or reply.get('state') or ''
    return raw.split('_')[-1]


def inlined(reply: Dict[str, Any]) -> List[Dict[str, Any]]:
    box = reply.get('response') or reply.get('dest') or {}
    items = box.get('inlinedResponses', [])
    if isinstance(items, dict):
        items = items.get('inlinedResponses', [])
    return items


def parse_lines(text: str, known: Optional[set] = None) -> List[Dict[str, Any]]:
    """Keep one object per question, first wins, only the listed keys; fences and junk are dropped."""
    rows: Dict[str, Dict[str, Any]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get('q'), str) and row['q'] not in rows and (known is None or row['q'] in known):
            rows[row['q']] = {k: row[k] for k in ('q',) + GROUPS if k in row}
    return list(rows.values())


def question_ids(folder: str) -> set:
    with open(os.path.join(folder, 'questions.jsonl'), encoding='utf-8') as source:
        return {json.loads(line)['id'] for line in source if line.strip()}


def parse_time(value: str) -> datetime:
    return datetime.strptime(value[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)


def fetch(folder: str) -> None:
    job = load_job()
    if not job or not job.get('name'):
        sys.exit('bench_model.py: no job in ' + job_path())
    reply = get(job['name'])
    state = state_of(reply)
    job['state'] = state or None
    save_job(job)
    print('state: ' + (state or 'unknown'))
    if state in ('FAILED', 'CANCELLED', 'EXPIRED'):
        print('error: ' + json.dumps(reply.get('error') or (reply.get('metadata') or {}).get('error') or reply)[:500])
        return
    if state != 'SUCCEEDED':
        return
    item = inlined(reply)[0]
    if item.get('error'):
        sys.exit('bench_model.py: request failed: ' + json.dumps(item['error'])[:500])
    response = item['response']
    text = ''.join(p.get('text', '') for p in response['candidates'][0]['content']['parts'] if not p.get('thought'))
    rows = parse_lines(text, question_ids(folder))
    with open(os.path.join(ROOT, OUT_FILE), 'w', encoding='utf-8') as out:
        out.write(''.join(json.dumps(r) + '\n' for r in rows))
    meta = response.get('usageMetadata', {})
    tokens_in = int(meta.get('promptTokenCount', 0))
    visible, thinking = int(meta.get('candidatesTokenCount', 0)), int(meta.get('thoughtsTokenCount', 0))
    cost = usd(tokens_in, visible + thinking)
    end = (reply.get('metadata') or {}).get('endTime') or reply.get('endTime') or (reply.get('metadata') or {}).get('updateTime')
    wall = '%d s' % (parse_time(end) - parse_time(job['submitted'])).total_seconds() if end else 'unknown'
    answered = sum(1 for r in rows if all(g in r for g in GROUPS))
    print('lines parsed: %d\nquestions answered: %d of %d\nprompt tokens: %d, output tokens: %d, thinking tokens: %d\ncost at batch prices: $%.4f\nwall time: %s' % (
        len(rows), answered, len(question_ids(folder)), tokens_in, visible, thinking, cost, wall))
    llm.COST.append({'t': now(), 'backend': 'gemini', 'model': MODEL, 'input': tokens_in, 'output': visible + thinking, 'usd': cost,
                     'cached': 'no', 'error': 'no', 'batch': True})




def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder')
    parser.add_argument('mode', nargs='?', choices=['count', 'submit', 'fetch'])
    for name in ('count', 'submit', 'fetch'):
        parser.add_argument('--' + name, dest='flag', action='store_const', const=name)
    args = parser.parse_args()
    mode = args.flag or args.mode
    if not mode:
        sys.exit('usage: bench_model.py FOLDER --count|--submit|--fetch')
    try:
        {'count': count, 'submit': submit, 'fetch': fetch}[mode](args.folder)
    except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as error:
        sys.exit('bench_model.py: ' + type(error).__name__ + (' ' + str(error.code) if isinstance(error, urllib.error.HTTPError) else ''))


if __name__ == '__main__':
    main()
