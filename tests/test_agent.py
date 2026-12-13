import io
import json
import os
import shutil
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import server  # noqa: E402
from renewal import guard, llm, mcp_server, tools  # noqa: E402
from renewal.drafts import MARK  # noqa: E402
from renewal.live import open_state  # noqa: E402

PILOT = ROOT / 'challenge' / 'data' / '1000' / 'renewal'
QUESTION = 'x29e267e6f08b'
SCRATCH = ROOT / 'scratch'


def question_row() -> dict:
    with open(PILOT / 'questions.jsonl', encoding='utf-8') as lines:
        return next(json.loads(line) for line in lines if '"%s"' % QUESTION in line)


class Scratch(unittest.TestCase):
    def setUp(self) -> None:
        SCRATCH.mkdir(exist_ok=True)
        self.dir = SCRATCH / ('t-' + self.id().split('.')[-1])
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.state = open_state(PILOT, str(self.dir / 'overlay'))
        self.addCleanup(self.state.close)
        q = question_row()
        self.args = (q['org'], q['viewer'], q['task'], q['at'])

    def ctx(self, **change) -> tools.Ctx:
        values = dict(zip(('org', 'viewer', 'task', 'at'), self.args))
        values.update(change)
        return tools.Ctx(self.state, values['org'], values['viewer'], values['task'], values['at'])


class ToolTests(Scratch):
    def test_groups_match_the_engine(self) -> None:
        ctx = self.ctx()
        self.assertEqual(tools.call(ctx, 'agreement')['agreement']['lot'], 'PN-N12')
        self.assertEqual(tools.call(ctx, 'price')['price']['bps'], 1000)
        self.assertTrue(tools.call(ctx, 'approval')['approval']['over_limit'])
        self.assertEqual(tools.call(ctx, 'followup')['followup']['state'], 'overdue')
        nxt = tools.call(ctx, 'next_action')
        self.assertEqual(nxt['next']['action'], 'request_hold')
        self.assertTrue(nxt['drafts']['supplier_hold']['text'].startswith(MARK))
        self.assertTrue(nxt['support'] and 'rejected' in nxt)

    def test_every_tool_refuses_a_viewer_without_access(self) -> None:
        ctx = self.ctx(viewer='nobody')
        for name in tools.TOOLS:
            result = tools.call(ctx, name, 'x644f190f879f')
            self.assertEqual(result, {'ok': False, 'refused': 'no access'}, name)

    def test_unknown_task_is_a_refusal(self) -> None:
        self.assertFalse(tools.call(self.ctx(task='nope'), 'agreement')['ok'])

    def test_evidence_visible_and_not_visible(self) -> None:
        ctx = self.ctx()
        seen = tools.call(ctx, 'evidence', 'x644f190f879f')
        self.assertTrue(seen['visible'])
        self.assertEqual(seen['table'], 'mail')
        self.assertEqual(tools.call(ctx, 'evidence', 'x0000000000000'), {'ok': False, 'visible': False})
        self.assertEqual(tools.call(self.ctx(at='2000-01-01T00:00+05:30'), 'evidence', 'x644f190f879f'), {'ok': False, 'refused': 'no access'})
        self.assertNotIn('_n', seen['record'])
        self.assertNotIn('at_s', seen['record'])

    def test_evidence_hides_records_recorded_after_the_clock(self) -> None:
        listing = tools.call(self.ctx(), 'timeline')['records']
        last = [r for r in listing if r['table'] != 'access'][-1]
        from renewal.load import format_time, parse_time
        before = format_time(parse_time(last['time']) - 60)
        self.assertTrue(tools.call(self.ctx(at=last['time']), 'evidence', last['id'])['visible'])
        self.assertEqual(tools.call(self.ctx(at=before), 'evidence', last['id']), {'ok': False, 'visible': False})

    def test_timeline_is_ordered_short_and_visible_only(self) -> None:
        ctx = self.ctx()
        out = tools.call(ctx, 'timeline')
        times = [r['time'] for r in out['records']]
        self.assertEqual(times, sorted(times))
        self.assertTrue(all(set(r) == {'id', 'table', 'time', 'kind'} and len(r['kind']) <= 20 for r in out['records']))
        self.assertTrue(all(t <= '2026-12-14T16:12+05:30' for t in times))

    def test_who_can_see_includes_the_viewer(self) -> None:
        out = tools.call(self.ctx(), 'who_can_see')
        self.assertIn(self.args[1], [v['viewer'] for v in out['viewers']])


class GuardTests(unittest.TestCase):
    RESULTS = {'price': {'ok': True, 'price': {'quote': 'x45d4a1e193d0', 'letter': 'x644f190f879f', 'annual': 5808000, 'increase': 528000, 'bps': 1000, 'year_one': 5928000}},
               'agreement': {'ok': True, 'agreement': {'source': 'xe0bab9171b00', 'lot': 'PN-N12', 'desk': 'd@s.example', 'original': 4800000, 'current': 5280000, 'cutoff': '2026-12-14T17:00+05:30'}}}

    def test_clean_text_passes(self) -> None:
        text = 'Quote x45d4a1e193d0 is INR 58,08,000 a year, up INR 5,28,000 or 10%, cut-off 2026-12-14T17:00+05:30.'
        self.assertEqual(guard.guard(text, self.RESULTS)[:2], (text, True))

    def test_unknown_id_fails(self) -> None:
        shown, ok, why = guard.guard('See x111111111111 for details.', self.RESULTS)
        self.assertFalse(ok)
        self.assertIn('unknown id x111111111111', why)
        self.assertEqual(shown, guard.template(self.RESULTS))

    def test_wrong_amount_and_percentage_fail(self) -> None:
        self.assertFalse(guard.guard('The annual price is INR 59,00,000.', self.RESULTS)[1])
        self.assertFalse(guard.guard('That is a 12% rise.', self.RESULTS)[1])
        self.assertFalse(guard.guard('That is 1200 bps.', self.RESULTS)[1])
        self.assertFalse(guard.guard('Cost is Rs 99 a year.', self.RESULTS)[1])

    def test_small_counts_and_times_are_not_amounts(self) -> None:
        self.assertTrue(guard.guard('12 buses, 3 riders, at 2026-12-14T16:12+05:30.', self.RESULTS)[1])

    def test_lakh_units_convert(self) -> None:
        self.assertTrue(guard.guard('Current charge is 52.8 lakh.', self.RESULTS)[1])
        self.assertFalse(guard.guard('Current charge is 50 lakh.', self.RESULTS)[1])

    def test_empty_text_falls_back(self) -> None:
        self.assertFalse(guard.guard('  ', self.RESULTS)[1])

    def test_refusal_template_has_no_details(self) -> None:
        text = guard.template({'agreement': {'ok': False, 'refused': 'no access'}})
        self.assertEqual(text, 'You do not have access to this task, so nothing can be shown.')


class LlmTests(Scratch):
    def setUp(self) -> None:
        super().setUp()
        self.calls = []

        def fake(prompt: str):
            self.calls.append(prompt)
            return 'fake-model', 'hello x45d4a1e193d0', 100, 50

        patches = [mock.patch.dict(llm.BACKENDS, {'fake': fake}), mock.patch.dict(os.environ, {'RENEWAL_LLM': 'fake'}),
                   mock.patch.object(llm, 'CACHE', llm.Lru(cap=2, directory=str(self.dir / 'cache'))),
                   mock.patch.object(llm, 'COST', llm.CostLog(str(self.dir / 'cost.jsonl'))),
                   mock.patch.object(llm, 'prices', lambda: {'fake-model': {'input': 1.0, 'output': 2.0}})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.parts = {'clock': 'c1', 'answer': {'a': 1}, 'user': 'why?'}

    def log(self) -> list:
        with open(self.dir / 'cost.jsonl', encoding='utf-8') as lines:
            return [json.loads(line) for line in lines]

    def test_call_cost_and_replay_is_free(self) -> None:
        text, usage = llm.explain(self.parts)
        again, usage2 = llm.explain(dict(self.parts, history=['ignored']))
        self.assertEqual((text, again), ('hello x45d4a1e193d0', 'hello x45d4a1e193d0'))
        self.assertEqual(len(self.calls), 1)
        self.assertAlmostEqual(usage['usd'], 200 / 1e6)
        self.assertTrue(usage2['cached'])
        rows = self.log()
        self.assertEqual([r['cached'] for r in rows], ['no', 'yes'])
        self.assertEqual(rows[1]['usd'], 0)
        self.assertEqual(set(rows[0]), {'t', 'backend', 'model', 'input', 'output', 'usd', 'cached', 'error'})
        self.assertEqual(llm.COST.spent_today(), rows[0]['usd'])

    def test_lru_cap_and_disk_cache(self) -> None:
        for user in ('a', 'b', 'c'):
            llm.explain(dict(self.parts, user=user))
        self.assertEqual(len(llm.CACHE.items), 2)
        self.assertEqual(len(os.listdir(self.dir / 'cache')), 3)
        llm.explain(dict(self.parts, user='a'))
        self.assertEqual(len(self.calls), 3)

    def test_prompt_has_no_system_text_and_one_user_turn(self) -> None:
        llm.explain(self.parts)
        self.assertIn('Tool results (JSON)', self.calls[0])
        self.assertTrue(self.calls[0].startswith(llm.INSTRUCTIONS))

    def test_failure_is_logged_and_raised_without_details(self) -> None:
        def broken(prompt: str):
            raise OSError('secret-key-123 in message')
        with mock.patch.dict(llm.BACKENDS, {'fake': broken}):
            with self.assertRaises(llm.LLMError) as caught:
                llm.explain(self.parts)
        self.assertNotIn('secret', str(caught.exception))
        self.assertEqual(self.log()[0]['error'], 'yes')

    def test_default_back_end_is_gemini_flash_lite(self) -> None:
        with mock.patch.dict(os.environ, clear=False):
            os.environ.pop('RENEWAL_LLM')
            with mock.patch.object(llm, 'gemini', lambda model, prompt: ('ok', 1, 1)):
                _, usage = llm.explain(self.parts)
        self.assertEqual((usage['backend'], usage['model']), ('gemini', 'gemini-3.1-flash-lite'))

    def test_price_table(self) -> None:
        table = json.loads((ROOT / 'renewal' / 'models.json').read_text())
        self.assertEqual(table['gemini-3.1-flash-lite'], {'input': 0.25, 'output': 1.5})
        self.assertEqual(table['claude-haiku-5-5'], {'input': 0.1, 'output': 0.5})
        self.assertNotIn('gemma-4-26b-a4b-it', table)

    def test_cost_log_day_total_is_read_from_the_file(self) -> None:
        llm.explain(self.parts)
        fresh = llm.CostLog(str(self.dir / 'cost.jsonl'))
        self.assertGreater(fresh.spent_today(), 0)


class ClaudeCliTests(Scratch):
    def test_subscription_run_has_no_bare_and_no_api_key(self):
        reply = mock.Mock(stdout=json.dumps({'result': ' ok ', 'usage': {'input_tokens': 3, 'output_tokens': 2}}))
        env = {'ANTHROPIC_API_KEY': 'sk-test', 'ANTHROPIC_AUTH_TOKEN': 'token', 'GEMINI_API_KEY': 'key', 'KEEP': '1', 'RENEWAL_HOME': str(self.dir)}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(llm.subprocess, 'run', return_value=reply) as run:
            result = llm.claude_cli('haiku', 'prompt')
        args, kwargs = run.call_args
        self.assertNotIn('--bare', args[0])
        self.assertIn('--system-prompt', args[0])
        for name in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'GEMINI_API_KEY'):
            self.assertNotIn(name, kwargs['env'])
        self.assertEqual(kwargs['env']['KEEP'], '1')
        self.assertEqual(kwargs['cwd'], str(self.dir))
        self.assertEqual(result, ('ok', 3, 2))


class McpTests(Scratch):
    def exchange(self, messages: list) -> list:
        sink = io.StringIO()
        mcp_server.serve(self.state, io.StringIO(''.join(json.dumps(m) + '\n' for m in messages)), sink)
        return [json.loads(line) for line in sink.getvalue().splitlines()]

    def test_scripted_session(self) -> None:
        org, viewer, task, at = self.args
        out = self.exchange([
            {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 't', 'version': '1'}}},
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
            {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'price', 'arguments': {'org': org, 'viewer': viewer, 'task': task, 'at': at}}},
            {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {'name': 'nope', 'arguments': {}}},
            {'jsonrpc': '2.0', 'id': 5, 'method': 'tools/call', 'params': {'name': 'price', 'arguments': {'org': org}}},
            {'jsonrpc': '2.0', 'id': 6, 'method': 'bogus'},
        ])
        self.assertEqual([m['id'] for m in out], [1, 2, 3, 4, 5, 6])
        self.assertEqual(out[0]['result']['protocolVersion'], '2025-06-18')
        self.assertIn('tools', out[0]['result']['capabilities'])
        listed = out[1]['result']['tools']
        self.assertEqual(len(listed), 8)
        self.assertTrue(all(t['inputSchema']['type'] == 'object' and t['description'] for t in listed))
        call = out[2]['result']
        self.assertFalse(call['isError'])
        self.assertEqual(json.loads(call['content'][0]['text'])['price']['bps'], 1000)
        self.assertEqual(out[3]['error']['code'], -32602)
        self.assertTrue(out[4]['result']['isError'])
        self.assertEqual(out[5]['error']['code'], -32601)

    def test_unknown_version_gets_the_latest_supported(self) -> None:
        out = self.exchange([{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '1999-01-01'}}])
        self.assertEqual(out[0]['result']['protocolVersion'], mcp_server.VERSIONS[0])

    def test_garbage_line_is_a_parse_error(self) -> None:
        sink = io.StringIO()
        mcp_server.serve(self.state, io.StringIO('not json\n'), sink)
        self.assertEqual(json.loads(sink.getvalue())['error']['code'], -32700)


class ServerTests(Scratch):
    def setUp(self) -> None:
        super().setUp()
        self.app = server.App(overlay_root=str(self.dir / 'ov'), daily_usd=1.0)
        self.addCleanup(self.app.close)
        self.cost = llm.CostLog(str(self.dir / 'cost.jsonl'))
        for p in (mock.patch.object(llm, 'COST', self.cost), mock.patch.object(llm, 'CACHE', llm.Lru()),
                  mock.patch.dict(os.environ, {'RENEWAL_LLM': 'fake'})):
            p.start()
            self.addCleanup(p.stop)
        self.reply = 'The quote x644f190f879f says INR 58,08,000.'
        patch = mock.patch.dict(llm.BACKENDS, {'fake': lambda prompt: ('fake', self.reply, 10, 10)})
        patch.start()
        self.addCleanup(patch.stop)

    def post(self, path: str, body: dict, ip: str = '1.1.1.1'):
        return server.dispatch(self.app, 'POST', path, json.dumps(body).encode(), ip)

    def chat_body(self, **extra) -> dict:
        org, viewer, task, at = self.args
        return dict({'size': '1000', 'org': org, 'viewer': viewer, 'task': task, 'at': at, 'message': 'What changed?', 'session': {}}, **extra)

    def test_health_and_routes(self) -> None:
        self.assertEqual(server.dispatch(self.app, 'GET', '/health', b'', 'a'), (200, {'ok': True}))
        self.assertEqual(server.dispatch(self.app, 'GET', '/nope', b'', 'a')[0], 404)
        self.assertEqual(server.dispatch(self.app, 'GET', '/chat', b'', 'a')[0], 405)
        self.assertEqual(server.dispatch(self.app, 'POST', '/chat', b'[1]', 'a')[0], 400)
        self.assertEqual(server.dispatch(self.app, 'POST', '/chat', b'{bad', 'a')[0], 400)

    def test_answer_by_question_and_by_fields_agree(self) -> None:
        status, one = self.post('/answer', {'size': '1000', 'question': QUESTION})
        org, viewer, task, at = self.args
        status2, two = self.post('/answer', {'size': '1000', 'org': org, 'viewer': viewer, 'task': task, 'at': at})
        self.assertEqual((status, status2), (200, 200))
        for group in ('agreement', 'price', 'approval', 'followup', 'next'):
            self.assertEqual(one[group], two[group])
        self.assertEqual(one['price']['annual'], 5808000)

    def test_answer_has_a_clean_supplier_hold_draft_and_evidence(self) -> None:
        _, out = self.post('/answer', {'size': '1000', 'question': QUESTION})
        hold = out['drafts']['supplier_hold']
        self.assertEqual(hold['kind'], 'supplier_hold')
        self.assertTrue(hold['subject'].startswith('HOLD PN-N12'))
        self.assertIn('\n\nHOLD PN-N12 / ', hold['text'])
        self.assertEqual(hold['leak_check'], {'clean': True, 'found': []})
        self.assertTrue(out['drafts']['reminder']['leak_check']['clean'])
        price = out['price']
        self.assertIn(price['quote'], out['evidence']['support']['price'])
        self.assertIn(price['letter'], out['evidence']['support']['price'])
        self.assertEqual(set(out['evidence']), {'support', 'rejected', 'claims'})
        self.assertEqual(out['q'], QUESTION)

    def test_leaking_supplier_draft_is_withheld_with_a_note(self) -> None:
        from renewal import drafts
        leaky = drafts.supplier_hold('PN-N12 price', 'd@s.example', 'Owner')
        with mock.patch.object(drafts, 'supplier_hold', lambda *a: leaky):
            _, out = self.post('/answer', {'size': '1000', 'question': QUESTION})
        self.assertIsNone(out['drafts']['supplier_hold'])
        self.assertIn('withheld', out['drafts']['note'])

    def test_no_access_gets_no_drafts_or_evidence(self) -> None:
        _, out = self.post('/answer', self.chat_body(viewer='nobody'))
        self.assertEqual(out, dict({g: None for g in server.GROUPS}, q=None, drafts=None, evidence=None))

    def test_chat_prompt_holds_only_in_view_ids(self) -> None:
        prompts = []
        llm.BACKENDS['fake'] = lambda prompt: prompts.append(prompt) or ('fake', 'See x644f190f879f.', 1, 1)
        _, out = self.post('/chat', self.chat_body(message='Why? x644f190f879f'))
        self.assertTrue(out['model_used'])
        ctx = self.ctx()
        visible = {r['id'] for r in tools.call(ctx, 'timeline')['records']}
        prompt_ids = guard.ids_in(prompts[0].split('Tool results (JSON):')[1])
        own = {self.args[1], self.args[2], ctx.view.room, tools.call(ctx, 'followup')['followup']['owner'], 'mc23e2d4e6a69'}
        self.assertTrue(prompt_ids <= visible | own, prompt_ids - visible - own)
        self.assertIn('supplier_hold', prompts[0])
        self.assertIn('claims', prompts[0])

    def test_event_needs_the_token(self) -> None:
        q = question_row()
        with open(PILOT / 'chat.jsonl', encoding='utf-8') as source:
            row = json.loads(source.readline())
        row['id'] = 'xddddddddddd0'
        body = json.dumps({'size': '1000', 'table': 'chat', 'record': row}).encode()

        def send(auth=None):
            return server.dispatch(self.app, 'POST', '/event', body, 'e', auth=auth)[0]
        with mock.patch.dict(os.environ):
            os.environ.pop('RENEWAL_EVENT_TOKEN', None)
            self.assertEqual(send('Bearer secret'), 403)
            os.environ['RENEWAL_EVENT_TOKEN'] = 'secret'
            self.assertEqual(send(), 401)
            self.assertEqual(send('Bearer wrong'), 401)
            self.assertEqual(send('Bearer secret'), 200)

    def test_only_bundled_sizes(self) -> None:
        self.assertEqual(self.post('/answer', {'size': '../x', 'question': QUESTION})[0], 400)
        self.assertEqual(self.post('/answer', {'size': '1000', 'question': 'missing'})[0], 400)

    def test_no_access_answers_null_and_chat_refuses_without_a_model_call(self) -> None:
        body = self.chat_body(viewer='nobody')
        status, out = self.post('/answer', body)
        self.assertEqual(out['agreement'], None)
        calls = []
        llm.BACKENDS['fake'] = lambda prompt: calls.append(prompt) or ('fake', 'x', 1, 1)
        status, chat = self.post('/chat', body)
        self.assertEqual(calls, [])
        self.assertEqual(chat['evidence'], [])
        self.assertFalse(chat['model_used'])

    def test_chat_good_text_is_shown_with_evidence_and_session(self) -> None:
        status, out = self.post('/chat', self.chat_body())
        self.assertEqual(status, 200)
        self.assertTrue(out['model_used'])
        self.assertEqual(out['text'], self.reply)
        self.assertEqual(out['evidence'], ['x644f190f879f'])
        self.assertEqual(out['session']['questions'], ['What changed?'])
        _, second = self.post('/chat', self.chat_body(session=out['session'], message='And now?'))
        self.assertEqual(second['session']['questions'], ['What changed?', 'And now?'])
        self.assertEqual(len(second['session']['clocks']), 2)

    def test_chat_bad_text_becomes_the_template(self) -> None:
        self.reply = 'Pay INR 99,99,999 to x123456789abc now.'
        _, out = self.post('/chat', self.chat_body())
        self.assertFalse(out['model_used'])
        self.assertIn('Agreement', out['text'])
        self.assertTrue(out['guard'])

    def test_model_failure_and_daily_cap_give_templates(self) -> None:
        def broken(prompt: str):
            raise OSError('boom')
        llm.BACKENDS['fake'] = broken
        _, out = self.post('/chat', self.chat_body())
        self.assertIn('Agreement', out['text'])
        llm.BACKENDS['fake'] = lambda prompt: ('fake', 'x', 1, 1)
        self.app.daily_usd = 0.0
        _, out = self.post('/chat', self.chat_body())
        self.assertFalse(out['model_used'])

    def test_session_is_capped(self) -> None:
        big = {'questions': ['q' * 5000] * 50, 'cited': ['x123456789abc'] * 100, 'clocks': ['c'] * 100}
        _, out = self.post('/chat', self.chat_body(session=big))
        self.assertLessEqual(len(json.dumps(out['session'])), server.SESSION_BYTES)
        self.assertLessEqual(len(out['session']['cited']), server.SESSION_CITED)

    def test_rate_limit_is_per_ip_and_bounded(self) -> None:
        limiter = server.Limiter(limit=2, window=10, cap=3)
        self.assertEqual([limiter.allow('a', 0), limiter.allow('a', 1), limiter.allow('a', 2)], [True, True, False])
        self.assertTrue(limiter.allow('b', 2))
        self.assertTrue(limiter.allow('a', 11))
        for n in range(20):
            limiter.allow('ip%d' % n, 12)
        self.assertLessEqual(len(limiter.seen), 3)

    def test_event_reanswers_and_validates(self) -> None:
        patch = mock.patch.dict(os.environ, {'RENEWAL_EVENT_TOKEN': 'secret'})
        patch.start()
        self.addCleanup(patch.stop)
        self.post = lambda path, body, ip='1.1.1.1': server.dispatch(self.app, 'POST', path, json.dumps(body).encode(), ip, auth='Bearer secret')
        q = question_row()
        bad = {'size': '1000', 'table': 'chat', 'record': {'id': 'c1', 'org': q['org']}}
        self.assertEqual(self.post('/event', bad)[0], 400)
        bad['record'] = {'id': 'c1', 'org': q['org'], 'room': 'r', 'at': 'not a time', 'writer': 'w', 'text': 't', 'link': 'l'}
        self.assertEqual(self.post('/event', bad)[0], 400)
        self.assertEqual(self.post('/event', {'size': '1000', 'table': 'zzz', 'record': {}})[0], 400)
        before = os.path.getsize(PILOT / 'chat.jsonl')
        with open(PILOT / 'chat.jsonl', encoding='utf-8') as source:
            row = json.loads(source.readline())
        row['id'] = 'xeeeeeeeeeeee'
        status, out = self.post('/event', {'size': '1000', 'table': 'chat', 'record': row})
        self.assertEqual(status, 200)
        self.assertTrue(out['answers'])
        self.assertEqual(os.path.getsize(PILOT / 'chat.jsonl'), before)
        self.assertEqual(self.post('/event', {'size': '1000', 'table': 'chat', 'record': row})[0], 200)

    def test_overlay_is_under_the_temp_dir_when_not_given(self) -> None:
        import tempfile
        app = server.App()
        root = app.overlay_root
        self.assertTrue(root.startswith(tempfile.gettempdir()))
        app.close()
        self.assertFalse(os.path.exists(root))

    def test_http_over_a_socket(self) -> None:
        httpd = server.make_server(self.app, '127.0.0.1', 0)
        self.addCleanup(httpd.server_close)
        port = httpd.server_address[1]

        def talk(raw: bytes) -> bytes:
            thread = threading.Thread(target=httpd.handle_request)
            thread.start()
            with socket.create_connection(('127.0.0.1', port), timeout=5) as conn:
                conn.sendall(raw)
                data = b''
                while True:
                    part = conn.recv(65536)
                    if not part:
                        break
                    data += part
            thread.join()
            return data

        ok = talk(b'GET /health HTTP/1.1\r\nHost: x\r\n\r\n')
        self.assertTrue(ok.startswith(b'HTTP/1.1 200 OK'))
        self.assertTrue(ok.endswith(b'{"ok": true}'))
        big = talk(b'POST /answer HTTP/1.1\r\nContent-Length: 70000\r\n\r\n')
        self.assertTrue(big.startswith(b'HTTP/1.1 413'))
        self.assertTrue(talk(b'POST /answer HTTP/1.1\r\n\r\n').startswith(b'HTTP/1.1 411'))
        self.assertTrue(talk(b'garbage\r\n\r\n').startswith(b'HTTP/1.1 400'))


@unittest.skipUnless(os.environ.get('RENEWAL_LIVE') == '1', 'set RENEWAL_LIVE=1 for the claude_cli smoke test')
class LiveSmoke(Scratch):
    def test_claude_cli_explains_and_replay_is_free(self) -> None:
        with mock.patch.dict(os.environ, {'RENEWAL_LLM': 'claude_cli', 'RENEWAL_HOME': str(self.dir)}), \
                mock.patch.object(llm, 'CACHE', llm.Lru()), mock.patch.object(llm, 'COST', llm.CostLog(str(self.dir / 'cost.jsonl'))):
            ctx = self.ctx()
            results = tools.run_all(ctx, [])
            parts = {'clock': ctx.at, 'answer': results, 'user': 'Are the buses booked?', 'history': []}
            text, usage = llm.explain(parts)
            shown, _, _ = guard.guard(text, results)
            self.assertTrue(shown)
            self.assertFalse(usage['cached'])
            self.assertTrue(llm.explain(parts)[1]['cached'])


if __name__ == '__main__':
    unittest.main()
