import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from renewal import server  # noqa: E402
from api import index  # noqa: E402
from renewal import llm  # noqa: E402
from renewal.engine import GROUPS, stream  # noqa: E402

PILOT = ROOT / 'challenge' / 'data' / '1000' / 'renewal'
QUESTION = 'x29e267e6f08b'
KEY = 'right-key'


def call(path: str, method: str = 'GET', body: dict = None, headers: dict = None, **extra):
    raw = json.dumps(body).encode() if body is not None else b''
    environ = {'REQUEST_METHOD': method, 'PATH_INFO': path, 'REMOTE_ADDR': '10.0.0.1', 'wsgi.input': io.BytesIO(raw),
               'CONTENT_LENGTH': str(len(raw)) if method == 'POST' else ''}
    environ.update({'HTTP_' + k.upper().replace('-', '_'): v for k, v in (headers or {}).items()})
    environ.update(extra)
    seen = {}
    chunks = index.app(environ, lambda status, head: seen.update(status=int(status.split()[0]), head=dict(head)))
    return seen['status'], json.loads(b''.join(chunks)), seen['head']


def tree() -> set:
    found = set()
    for folder, names, files in os.walk(ROOT):
        names[:] = [n for n in names if n not in ('.git', '__pycache__')]
        found.update(os.path.join(folder, f) + ':%d' % os.path.getsize(os.path.join(folder, f)) for f in files)
    return found


class Hosted(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        for patch in (mock.patch.object(index, '_app', None), mock.patch.object(llm, 'COST', llm.CostLog(os.path.join(self.temp.name, 'cost.jsonl'))),
                      mock.patch.object(llm, 'CACHE', llm.Lru()), mock.patch.dict(os.environ, {'RENEWAL_LLM': 'fake'}),
                      mock.patch.dict(llm.BACKENDS, {'fake': lambda prompt: ('fake', 'The letter x644f190f879f.', 1, 1)}),
                      mock.patch.object(index.tempfile, 'gettempdir', lambda: self.temp.name)):
            patch.start()
            self.addCleanup(patch.stop)
        for name in ('RENEWAL_CHAT_KEY', 'RENEWAL_EVENT_TOKEN', 'RENEWAL_DAILY_USD', 'RENEWAL_RATE_LIMIT'):
            os.environ.pop(name, None)
        self.addCleanup(self.close)

    def close(self) -> None:
        if index._app is not None:
            index._app.close()

    def chat_body(self) -> dict:
        with open(PILOT / 'questions.jsonl', encoding='utf-8') as lines:
            q = next(json.loads(line) for line in lines if QUESTION in line)
        return {'size': '1000', 'org': q['org'], 'viewer': q['viewer'], 'task': q['task'], 'at': q['at'], 'message': 'What changed?'}

    def test_health(self) -> None:
        status, body, head = call('/health')
        self.assertEqual((status, body, head['Content-Type']), (200, {'ok': True}, 'application/json'))

    def test_answer_matches_run_py(self) -> None:
        rows = []
        stream(str(PILOT), rows.append)
        expected = next(json.loads(r) for r in rows if QUESTION in r)
        status, body, _ = call('/answer', 'POST', {'size': '1000', 'question': QUESTION})
        self.assertEqual(status, 200)
        self.assertEqual({g: body[g] for g in GROUPS}, {g: expected[g] for g in GROUPS})

    def test_answer_names_the_staff_it_mentions(self) -> None:
        _, body, _ = call('/answer', 'POST', {'size': '1000', 'question': QUESTION})
        self.assertEqual(body['people'][body['followup']['owner']], 'Arjun Mehta')
        self.assertTrue(all(isinstance(name, str) and name for name in body['people'].values()))
        _, hidden, _ = call('/answer', 'POST', {'size': '1000', 'question': 'x1c2d4486a21a'})
        self.assertEqual(hidden['people'], {})

    def test_rejected_records_carry_a_summary_and_graded_fields_stay(self) -> None:
        _, body, _ = call('/answer', 'POST', {'size': '1000', 'question': QUESTION})
        rejected = [r for items in body['evidence']['rejected'].values() for r in items]
        self.assertTrue(rejected)
        self.assertTrue(all(isinstance(r['summary'], str) and r['summary'] for r in rejected))
        by_id = {r['id']: r['summary'] for r in rejected}
        self.assertEqual(by_id['x052b1c580f99'], 'Handoff to Nisha Paul, proposed, 14 Dec 15:45 IST')
        self.assertTrue(by_id['xf95fe0476911'].startswith('Sent mail from arjun.mehta'))
        rows = []
        stream(str(PILOT), rows.append)
        graded = next(json.loads(r) for r in rows if QUESTION in r)
        plain = {g: [{k: v for k, v in r.items() if k != 'summary'} for r in items] for g, items in body['evidence']['rejected'].items()}
        self.assertEqual(plain, graded['evidence']['rejected'] if 'evidence' in graded else plain)

    def test_answer_gives_the_approval_detail(self) -> None:
        _, body, _ = call('/answer', 'POST', {'size': '1000', 'question': QUESTION})
        detail = body['approval_detail']
        self.assertEqual((detail['max_bps'], detail['year_one_limit']), (600, 5800000))
        self.assertEqual(detail['quote_revision'], 2)
        self.assertEqual(detail['vp']['name'], 'Vikram Shah')
        self.assertTrue(detail['vp']['decision'] and detail['finance']['name'])
        self.assertIsNone(call('/answer', 'POST', {'size': '1000', 'question': 'x1c2d4486a21a'})[1]['approval_detail'])

    def test_questions_list_and_chat_by_question(self) -> None:
        with mock.patch.dict(os.environ, {'RENEWAL_CHAT_KEY': KEY}):
            status, rows, _ = call('/questions', QUERY_STRING='size=1000')
            self.assertEqual((status, rows[0]['id'].startswith('x')), (200, True))
            self.assertEqual(call('/chat', 'POST', {'size': '1000', 'question': QUESTION, 'message': 'Hi'})[0], 401)

    def test_timeline_needs_the_key_and_shows_the_as_of_view(self) -> None:
        body = {'size': '1000', 'question': QUESTION}
        self.assertEqual(call('/timeline', 'POST', body, {'X-Renewal-Key': KEY})[0], 403)
        with mock.patch.dict(os.environ, {'RENEWAL_CHAT_KEY': KEY}):
            self.assertEqual(call('/timeline', 'POST', body)[0], 401)
            self.assertEqual(call('/timeline', 'POST', body, {'X-Renewal-Key': 'wrong'})[0], 401)
            self.assertEqual(call('/timeline', 'POST', {'size': '1000', 'question': 5}, {'X-Renewal-Key': KEY})[0], 400)
            status, out, _ = call('/timeline', 'POST', body, {'X-Renewal-Key': KEY})
            _, late, _ = call('/timeline', 'POST', dict(body, question='x708fb3f590a1'), {'X-Renewal-Key': KEY})
            _, hidden, _ = call('/timeline', 'POST', dict(body, question='x1c2d4486a21a'), {'X-Renewal-Key': KEY})
        self.assertEqual(status, 200)
        self.assertEqual(set(out['records'][0]), {'id', 'table', 'lane', 'at', 'kind', 'summary', 'visible', 'why', 'role'})
        self.assertEqual({r['role'] for r in out['records'] if r['visible']}, {'used', 'rejected', 'other'})
        self.assertTrue(all(r['role'] is None for r in out['records'] if not r['visible']))
        self.assertEqual({r['lane'] for r in out['records']}, {'supplier', 'approvals', 'followup', 'reminders'})
        self.assertEqual(out['records'], sorted(out['records'], key=lambda r: r['at']))
        self.assertGreaterEqual(out['count'], len(out['records']))
        future = {r['id'] for r in out['records'] if r['why'] == 'future'}
        self.assertIn('x130512d1091d', future)
        self.assertEqual({r['id'] for r in late['records'] if r['why'] == 'future'}, {'xaea2bfbc0ab2'})
        self.assertTrue(all(r['why'] == 'access' and not r['visible'] for r in hidden['records']))
        self.assertEqual((out['markers']['promise_due'], out['markers']['cutoff']), ('2026-12-14T15:30+05:30', '2026-12-14T17:00+05:30'))
        stops = out['markers']['stops']
        self.assertEqual([s['at'][11:] for s in stops], ['16:12+05:30', '16:12+05:30', '16:24+05:30', '16:36+05:30', '16:43+05:30', '16:48+05:30', '17:01+05:30'])
        self.assertEqual({s['id']: s['allowed'] for s in stops}['x1c2d4486a21a'], False)
        self.assertEqual(next(s['name'] for s in stops if s['id'] == QUESTION), 'Leena Das')

    def test_tasks_carry_lot_desk_city_and_outcome(self) -> None:
        _, tasks, _ = call('/tasks', QUERY_STRING='size=1000')
        found = next(t for t in tasks if t['id'] == 'x79d7179279ab')
        self.assertEqual((found['lot'], found['desk'], found['city']), ('PN-N12', 'pune.nights@copperleaf.example', 'Pune'))
        self.assertEqual(found['outcome'], {'reserved': True, 'state': 'late', 'action': 'closed'})
        self.assertTrue(all(set(t['outcome']) == {'reserved', 'state', 'action'} for t in tasks))

    def test_event_is_always_off(self) -> None:
        with mock.patch.dict(os.environ, {'RENEWAL_EVENT_TOKEN': 'secret'}):
            status, _, _ = call('/event', 'POST', {'size': '1000', 'table': 'chat', 'record': {}}, {'Authorization': 'Bearer secret'})
        self.assertEqual(status, 403)

    def test_chat_key(self) -> None:
        body = self.chat_body()
        self.assertEqual(call('/chat', 'POST', body, {'X-Renewal-Key': KEY})[0], 403)
        with mock.patch.dict(os.environ, {'RENEWAL_CHAT_KEY': KEY}):
            self.assertEqual(call('/chat', 'POST', body)[0], 401)
            self.assertEqual(call('/chat', 'POST', body, {'X-Renewal-Key': 'wrong'})[0], 401)
            status, out, _ = call('/chat', 'POST', body, {'X-Renewal-Key': KEY})
        self.assertEqual(status, 200)
        self.assertTrue(out['model_used'])
        self.assertEqual(out['text'], 'The letter x644f190f879f.')

    def test_record_needs_the_key_and_hides_other_records(self) -> None:
        body = {'size': '1000', 'question': QUESTION, 'id': 'x644f190f879f'}
        self.assertEqual(call('/record', 'POST', body, {'X-Renewal-Key': KEY})[0], 403)
        with mock.patch.dict(os.environ, {'RENEWAL_CHAT_KEY': KEY}):
            self.assertEqual(call('/record', 'POST', body)[0], 401)
            self.assertEqual(call('/record', 'POST', body, {'X-Renewal-Key': 'wrong'})[0], 401)
            status, out, _ = call('/record', 'POST', body, {'X-Renewal-Key': KEY})
            self.assertEqual(status, 200)
            support = call('/answer', 'POST', {'size': '1000', 'question': QUESTION})[1]['evidence']['support']
            seen = next(i for ids in support.values() for i in ids)
            _, shown, _ = call('/record', 'POST', dict(body, id=seen), {'X-Renewal-Key': KEY})
            self.assertTrue(shown['visible'])
            self.assertEqual(shown['record']['id'], seen)
            owner = call('/answer', 'POST', {'size': '1000', 'question': QUESTION})[1]['followup']['owner']
            _, person, _ = call('/record', 'POST', dict(body, id=owner), {'X-Renewal-Key': KEY})
            self.assertEqual((person['table'], person['record']['name']), ('staff', 'Arjun Mehta'))
            self.assertEqual(call('/record', 'POST', dict(body, id=owner, question='x1c2d4486a21a'), {'X-Renewal-Key': KEY})[1], {'visible': False})
            self.assertEqual(call('/record', 'POST', dict(body, id='nope'), {'X-Renewal-Key': KEY})[1], {'visible': False})
            self.assertEqual(call('/record', 'POST', dict(body, id=5), {'X-Renewal-Key': KEY})[0], 400)

    def test_hosted_defaults(self) -> None:
        call('/health')
        self.assertTrue(index._app.hosted)
        self.assertEqual(index._app.daily_usd, 0.50)
        self.assertTrue(index._app.overlay_root.startswith(self.temp.name))
        self.assertIs(index.get_app(), index._app)
        with mock.patch.dict(os.environ, {'RENEWAL_DAILY_USD': '2'}):
            index._app.close()
            index._app = None
            self.assertEqual(index.get_app().daily_usd, 2.0)

    def test_rate_limit_keys_on_forwarded_for(self) -> None:
        with mock.patch.dict(os.environ, {'RENEWAL_RATE_LIMIT': '2'}):
            seen = [call('/health', headers={'X-Forwarded-For': '1.1.1.1, 9.9.9.9'})[0] for _ in range(3)]
            self.assertEqual(seen, [200, 200, 429])
            self.assertEqual(call('/health', headers={'X-Forwarded-For': '2.2.2.2, 9.9.9.9'})[0], 200)
            self.assertEqual(call('/health', headers={'X-Forwarded-For': '1.1.1.1'}, REMOTE_ADDR='5.5.5.5')[0], 429)
            self.assertEqual([call('/health')[0] for _ in range(3)], [200, 200, 429])

    def test_body_and_method_limits(self) -> None:
        big = {'wsgi.input': io.BytesIO(b'x' * 70000), 'CONTENT_LENGTH': '70000'}
        self.assertEqual(call('/answer', 'POST', **big)[0], 413)
        self.assertEqual(call('/answer', 'POST', CONTENT_LENGTH='')[0], 411)
        self.assertEqual(call('/answer', 'POST', CONTENT_LENGTH='x')[0], 400)
        self.assertEqual(call('/answer')[0], 405)
        self.assertEqual(call('/nope')[0], 404)

    def test_no_file_is_written_outside_the_temp_dir(self) -> None:
        before = tree()
        with mock.patch.dict(os.environ, {'RENEWAL_CHAT_KEY': KEY}):
            call('/health')
            call('/answer', 'POST', {'size': '1000', 'question': QUESTION})
            call('/chat', 'POST', self.chat_body(), {'X-Renewal-Key': KEY})
        self.assertEqual(tree(), before)
        self.assertTrue(os.listdir(self.temp.name))


class Import(unittest.TestCase):
    def test_state_goes_to_the_temp_dir_and_no_socket_server_is_loaded(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            code = ('import sys, tempfile; sys.path.insert(0, %r); import api.index, renewal.llm as llm; '
                    'print(llm.state_dir().startswith(tempfile.gettempdir()), "socketserver" in sys.modules)' % str(ROOT))
            env = dict(os.environ, RENEWAL_HOME='/nonexistent/home', TMPDIR=home)
            out = subprocess.run([sys.executable, '-c', code], cwd=home, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(out.stdout.split(), ['True', 'False'], out.stderr)
            self.assertFalse(os.path.exists('/nonexistent'))


if __name__ == '__main__':
    unittest.main()
