"""Minimal JSON HTTP server over the engine: python3 server.py [--port 8080] [--host 127.0.0.1].

Routes: GET /health, GET /questions?size=1000|10000, GET /tasks?size=1000|10000; POST /answer, /chat, /record, /event. Only the two bundled data folders are reachable.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import shutil
import signal
import sys
import tempfile
import time
from collections import OrderedDict
from urllib.parse import parse_qs

from renewal import facts, guard, llm, tools
from renewal.engine import GROUPS
from renewal.fmt import clock_of
from renewal.live import EVENT_TABLES, apply_event, open_state
from renewal.load import stamp

ROOT = os.path.dirname(os.path.abspath(__file__))
SIZES = ('1000', '10000')
MAX_BODY = 64 * 1024
MAX_LINE = 8192
MAX_HEADERS = 64
RATE_LIMIT = 60
RATE_WINDOW = 60
RATE_IPS = 1024
SESSION_BYTES = 4096
SESSION_QUESTIONS = 5
STAFF_ORGS = 16
SESSION_CLOCKS = 10
SESSION_CITED = 30
EVIDENCE_PER_TURN = 5
REASONS = {400: 'Bad Request', 401: 'Unauthorized', 403: 'Forbidden', 404: 'Not Found', 405: 'Method Not Allowed', 411: 'Length Required', 413: 'Payload Too Large',
           429: 'Too Many Requests', 500: 'Internal Server Error', 200: 'OK'}
REQUIRED = {
    'access': ['room', 'at', 'viewer', 'state'], 'chat': ['room', 'at', 'writer', 'text', 'link'],
    'documents': ['room', 'at', 'kind', 'status', 'parent', 'text'],
    'handoffs': ['room', 'at', 'task', 'to', 'status'],
    'mail': ['room', 'at', 'sender', 'to', 'body', 'delivery', 'files'],
    'policy': ['room', 'at', 'vp', 'finance', 'max_bps', 'year_one_limit'],
    'reminders': ['room', 'at', 'task', 'owner', 'due', 'status'],
    'signoffs': ['room', 'at', 'quote', 'by', 'decision'], 'staff': ['email'],
    'tasks': ['room', 'at', 'source', 'owner', 'due'], 'questions': ['viewer', 'task', 'at'],
}
ID_TOKEN = re.compile(r'\b[a-z]{1,4}[0-9a-f]{12}\b')

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, List, Optional, Tuple

    from renewal.live import State

    Body = Dict[str, Any]


class BadRequest(Exception):
    """A request the client got wrong; the message is safe to show."""


class Limiter:
    """Per-IP fixed-window counter with bounded, expiring state."""

    def __init__(self, limit: int = RATE_LIMIT, window: int = RATE_WINDOW, cap: int = RATE_IPS) -> None:
        self.limit, self.window, self.cap = limit, window, cap
        self.seen: 'OrderedDict[str, Tuple[float, int]]' = OrderedDict()

    def allow(self, ip: str, now: float) -> bool:
        while self.seen:
            first = next(iter(self.seen))
            if now - self.seen[first][0] < self.window and len(self.seen) < self.cap:
                break
            del self.seen[first]
        start, count = self.seen.get(ip, (now, 0))
        if now - start >= self.window:
            start, count = now, 0
        if count >= self.limit:
            self.seen[ip] = (start, count)
            self.seen.move_to_end(ip)
            return False
        self.seen[ip] = (start, count + 1)
        self.seen.move_to_end(ip)
        return True


class App:
    """State per bundled size, the rate limiter and the model switch."""

    def __init__(self, overlay_root: Optional[str] = None, daily_usd: Optional[float] = None, hosted: bool = False) -> None:
        self.hosted = hosted
        self.owns_overlay = overlay_root is None
        self.overlay_root = overlay_root or tempfile.mkdtemp(prefix='renewal-overlay-', dir=tempfile.gettempdir())
        self.states: Dict[str, State] = {}
        self.questions: Dict[str, Dict[str, Any]] = {}
        self.listed: Dict[str, List[Dict[str, Any]]] = {}
        self.summaries: Dict[str, List[Dict[str, Any]]] = {}
        self.staff: 'OrderedDict[Tuple[str, str], List[str]]' = OrderedDict()
        self.limiter = Limiter(limit=int(os.environ.get('RENEWAL_RATE_LIMIT', RATE_LIMIT)))
        self.daily_usd = float(os.environ.get('RENEWAL_DAILY_USD', '1.0')) if daily_usd is None else daily_usd

    def close(self) -> None:
        for state in self.states.values():
            state.close()
        if self.owns_overlay:
            shutil.rmtree(self.overlay_root, ignore_errors=True)

    def state(self, size: Any) -> State:
        if size not in SIZES:
            raise BadRequest('size must be "1000" or "10000"')
        if size not in self.states:
            folder = os.path.join(ROOT, 'challenge', 'data', size, 'renewal')
            self.states[size] = open_state(folder, os.path.join(self.overlay_root, size))
        return self.states[size]

    def question(self, size: str, question_id: str) -> Dict[str, Any]:
        """A question row of the data folder, found through an id map built on first use."""
        state = self.state(size)
        if size not in self.questions:
            parts = state.index.tables['questions'].parts
            self.questions[size] = {row['id']: key for key in parts for row in state.index.rows('questions', key)}
        key = self.questions[size].get(question_id)
        if key is None:
            raise BadRequest('unknown question')
        return next(r for r in state.index.rows('questions', key) if r['id'] == question_id)

    def folder_rows(self, size: str, name: str) -> List[Dict[str, Any]]:
        path = os.path.join(ROOT, 'challenge', 'data', size, 'renewal', name + '.jsonl')
        with open(path, encoding='utf-8') as lines:
            return [json.loads(line) for line in lines if line.strip()]

    def question_list(self, size: Any) -> List[Dict[str, Any]]:
        """Every question of the bundled data folder in file order, read once per process."""
        if size not in SIZES:
            raise BadRequest('size must be "1000" or "10000"')
        if size not in self.listed:
            names = {(r['org'], r['id']): r['name'] for r in self.folder_rows(size, 'staff')}
            titles = {(r['org'], r['id']): r['title'] for r in self.folder_rows(size, 'tasks')}
            self.listed[size] = [dict({k: row[k] for k in ('id', 'org', 'viewer', 'task', 'at', 'text')},
                                      task_title=titles.get((row['org'], row['task'])), asker_name=names.get((row['org'], row['viewer'])))
                                 for row in self.folder_rows(size, 'questions')]
        return self.listed[size]

    def task_list(self, size: Any) -> List[Dict[str, Any]]:
        """One summary per task that has questions: id, org, title, owner name, due time and question count."""
        questions = self.question_list(size)
        if size not in self.summaries:
            names = {(r['org'], r['id']): r['name'] for r in self.folder_rows(size, 'staff')}
            tasks = {(r['org'], r['id']): r for r in self.folder_rows(size, 'tasks')}
            counts: Dict[Tuple[str, str], int] = {}
            for q in questions:
                counts[(q['org'], q['task'])] = counts.get((q['org'], q['task']), 0) + 1
            self.summaries[size] = [
                {'id': task, 'org': org, 'title': (tasks.get((org, task)) or {}).get('title'),
                 'owner_name': names.get((org, (tasks.get((org, task)) or {}).get('owner'))),
                 'due': (tasks.get((org, task)) or {}).get('due'), 'questions': n}
                for (org, task), n in counts.items()]
        return self.summaries[size]

    def staff_of(self, size: str, ctx: tools.Ctx) -> List[str]:
        """The org's staff names for the guard, kept for the last STAFF_ORGS orgs."""
        key = (size, ctx.org)
        if key not in self.staff:
            self.staff[key] = tools.staff_names(ctx)
            if len(self.staff) > STAFF_ORGS:
                self.staff.popitem(last=False)
        self.staff.move_to_end(key)
        return self.staff[key]

    def model_on(self) -> bool:
        return llm.COST.spent_today() < self.daily_usd

    def answer(self, body: Body) -> Body:
        size = body.get('size')
        state = self.state(size)
        qid = None
        if isinstance(body.get('question'), str):
            qid = body['question']
            row = self.question(size, qid)
            ctx = ctx_of(state, row)
        else:
            ctx = ctx_of(state, body)
        if not ctx.allowed:
            return dict({g: None for g in GROUPS}, q=qid, drafts=None, evidence=None, people={}, approval_detail=None)
        return dict(ctx.groups(), q=qid, drafts=ctx.drafts(), evidence=with_summaries(ctx, ctx.evidence()), people=people_of(ctx),
                                         approval_detail=approval_detail(ctx))

    def chat(self, body: Body) -> Body:
        state = self.state(body.get('size'))
        message = body.get('message')
        if not isinstance(message, str) or not message.strip() or len(message) > 2000:
            raise BadRequest('message must be a non-empty string under 2000 characters')
        session = body.get('session') if isinstance(body.get('session'), dict) else {}
        if isinstance(body.get('question'), str):
            ctx = ctx_of(state, self.question(body['size'], body['question']))
        else:
            ctx = ctx_of(state, body)
        asked = []
        for rid in ID_TOKEN.findall(message) + list(reversed([c for c in session.get('cited', []) if isinstance(c, str)])):
            if rid not in asked and ID_TOKEN.fullmatch(rid):
                asked.append(rid)
        results = tools.run_all(ctx, asked[:EVIDENCE_PER_TURN])
        history = [q for q in session.get('questions', []) if isinstance(q, str)][-SESSION_QUESTIONS:]
        text, used_model, reasons, blocked = None, False, [], None
        if ctx.allowed and self.model_on():
            parts = {'clock': ctx.at, 'now': clock_of(ctx.at), 'facts': facts.lines(facts.build(results)), 'user': message,
                     'history': [q[:300] for q in history]}
            try:
                draft, _usage = llm.explain(parts)
                text, used_model, reasons = guard.guard(draft, results, message, self.staff_of(body['size'], ctx))
                blocked = None if used_model else draft
            except llm.LLMError:
                reasons = ['model unavailable']
        if text is None:
            text = guard.template(results)
        cited = sorted(guard.ids_in(text))
        return {'text': text, 'evidence': cited, 'model_used': used_model, 'guard': reasons, 'blocked': blocked,
                'session': next_session(session, ctx, message, cited)}

    def record(self, body: Body) -> Body:
        state = self.state(body.get('size'))
        record_id = body.get('id')
        if not isinstance(record_id, str) or not isinstance(body.get('question'), str):
            raise BadRequest('question and id must be strings')
        ctx = ctx_of(state, self.question(body['size'], body['question']))
        result = tools.evidence(ctx, record_id)
        if result.get('visible'):
            return result
        named = people_of(ctx) if ctx.allowed else {}
        if record_id in named:
            return {'ok': True, 'visible': True, 'table': 'staff', 'record': {'id': record_id, 'name': named[record_id]}}
        return {'visible': False}

    def event(self, body: Body) -> Body:
        state = self.state(body.get('size'))
        table, record = body.get('table'), body.get('record')
        validate_event(table, record)
        rows = apply_event(state, table, record)
        if table == 'staff':
            self.staff.pop((body['size'], record['org']), None)
        if table in ('questions', 'tasks'):
            self.questions.pop(body['size'], None)
        return {'answers': rows}


def summary_of(ctx: tools.Ctx, table: str, row: Dict[str, Any]) -> str:
    """One short line saying what a visible record is."""
    from renewal.drafts import clock
    from renewal.load import format_time

    def name(who: Any) -> str:
        found = ctx.live_view().store.staff(ctx.org, who) if isinstance(who, str) else None
        return found['name'] if found else str(who)

    when = clock(format_time(row['at_s']))
    first = lambda text: ' '.join(str(text).split())[:70]
    if table == 'mail':
        kind = 'Sent' if row.get('delivery') == 'delivered' else 'Received' if row.get('delivery') == 'received' else str(row.get('delivery'))
        return '%s mail from %s, "%s", %s' % (kind, row['sender'], first(row.get('subject', '')), when)
    if table == 'documents':
        parts = [str(row.get('kind')), 'revision %s' % row['revision'] if row.get('revision') else None,
                 'lot %s' % row['lot'] if row.get('lot') else None, str(row.get('status')) if row.get('status') else None]
        return '%s, %s' % (', '.join(p for p in parts if p), first(row.get('title', '')))
    if table == 'signoffs':
        return '%s said "%s", %s' % (name(row['by']), row['decision'], when)
    if table == 'handoffs':
        return 'Handoff to %s, %s, %s' % (name(row['to']), row['status'], when)
    if table == 'chat':
        return '%s: "%s", %s' % (name(row['writer']), first(row['text']), when)
    if table == 'policy':
        return 'Policy by VP %s and Finance %s, increase limit %g%%, %s' % (name(row['vp']), name(row['finance']), row['max_bps'] / 100, when)
    if table == 'reminders':
        return 'Reminder for %s, due %s, %s' % (name(row['owner']), clock(row['due']), row['status'])
    return table


def with_summaries(ctx: tools.Ctx, evidence: Dict[str, Any]) -> Dict[str, Any]:
    """The evidence with a `summary` on every rejected record the viewer can see."""
    from renewal.index import ROOM_TABLES
    from renewal.view import seen
    rows = {}
    for table in ROOM_TABLES:
        for row in seen(ctx.live_view(), table):
            rows[(table, row['id'])] = row
    rejected = {g: [dict(r, summary=summary_of(ctx, r['table'], rows[(r['table'], r['id'])]) if (r['table'], r['id']) in rows else None)
                    for r in items] for g, items in evidence['rejected'].items()}
    return dict(evidence, rejected=rejected)


def approval_detail(ctx: tools.Ctx) -> Optional[Dict[str, Any]]:
    """Policy limits, the quote revision and each sign-off's signer and decision, read through the View."""
    from renewal.view import seen
    out = ctx.explained()
    approval, price = out['approval'], out['price']
    if not approval:
        return None
    view = ctx.live_view()

    def one(table: str, record_id: Any) -> Optional[Dict[str, Any]]:
        return next((r for r in seen(view, table) if r['id'] == record_id), None) if record_id else None

    policy = one('policy', approval.get('policy'))
    quote = one('documents', price['quote']) if price else None
    signed = {}
    for key in ('vp', 'finance'):
        vote = one('signoffs', approval.get(key))
        who = view.store.staff(ctx.org, vote['by']) if vote else None
        signed[key] = {'by': vote['by'], 'name': who['name'] if who else None, 'decision': vote['decision']} if vote else None
    return {'max_bps': policy['max_bps'] if policy else None, 'year_one_limit': policy['year_one_limit'] if policy else None,
            'quote_revision': quote.get('revision') if quote else None, 'vp': signed['vp'], 'finance': signed['finance']}


def people_of(ctx: tools.Ctx) -> Dict[str, str]:
    """Names of the staff the answer names: viewer, owner, sign-off authors, handoff target and chat claim authors."""
    from renewal.view import seen
    out = ctx.explained()
    wanted = [ctx.viewer, (out['followup'] or {}).get('owner')]
    approval = out['approval'] or {}
    signed = {a for a in (approval.get('vp'), approval.get('finance')) if a}
    wanted += [r['by'] for r in seen(ctx.live_view(), 'signoffs') if r['id'] in signed]
    wanted += [r['to'] for r in seen(ctx.live_view(), 'handoffs') if r['id'] == (out['followup'] or {}).get('handoff')]
    wanted += [c['by'] for c in out['claims'] if c['table'] == 'chat']
    people = {}
    for who in wanted:
        row = ctx.live_view().store.staff(ctx.org, who) if isinstance(who, str) else None
        if row:
            people[who] = row['name']
    return people


def ctx_of(state: State, body: Body) -> tools.Ctx:
    for field in ('org', 'viewer', 'task', 'at'):
        if not isinstance(body.get(field), str):
            raise BadRequest('org, viewer, task and at must be strings')
    try:
        return tools.Ctx(state, body['org'], body['viewer'], body['task'], body['at'])
    except ValueError:
        raise BadRequest('at is not a time') from None


def chat_authorized(key: Optional[str]) -> int:
    """0 if the key matches RENEWAL_CHAT_KEY, 403 if no key is configured, 401 otherwise."""
    expected = os.environ.get('RENEWAL_CHAT_KEY')
    if not expected:
        return 403
    if key and hmac.compare_digest(key.encode(), expected.encode()):
        return 0
    return 401


def authorized(header: Optional[str]) -> int:
    """0 if the bearer token matches RENEWAL_EVENT_TOKEN, 403 if events are disabled, 401 otherwise."""
    token = os.environ.get('RENEWAL_EVENT_TOKEN')
    if not token:
        return 403
    kind, _, given = (header or '').partition(' ')
    if kind.lower() == 'bearer' and hmac.compare_digest(given.strip().encode(), token.encode()):
        return 0
    return 401


def validate_event(table: Any, record: Any) -> None:
    if table not in EVENT_TABLES or not isinstance(record, dict):
        raise BadRequest('table must be one of the data tables and record an object')
    for field in ['id', 'org'] + REQUIRED[table]:
        if field not in record:
            raise BadRequest('record needs field ' + field)
    if not isinstance(record['id'], str) or not isinstance(record['org'], str):
        raise BadRequest('id and org must be strings')
    try:
        stamp(record, 0)
    except (ValueError, TypeError, AttributeError):
        raise BadRequest('a time field is not a time') from None


def next_session(session: Body, ctx: tools.Ctx, message: str, cited: List[str]) -> Body:
    """Echo of the client's session plus this turn, capped in size; the server keeps nothing."""
    old_cited = [c for c in session.get('cited', []) if isinstance(c, str) and ID_TOKEN.fullmatch(c)]
    out = {'task': ctx.task_id, 'viewer': ctx.viewer,
           'clocks': ([c for c in session.get('clocks', []) if isinstance(c, str)] + [ctx.at])[-SESSION_CLOCKS:],
           'questions': ([q[:300] for q in session.get('questions', []) if isinstance(q, str)] + [message[:300]])[-SESSION_QUESTIONS:],
           'cited': [c for c in dict.fromkeys(old_cited + cited)][-SESSION_CITED:]}
    while len(json.dumps(out)) > SESSION_BYTES and out['questions']:
        out['questions'].pop(0)
    return out


def dispatch(app: App, method: str, path: str, body_bytes: bytes, ip: str, now: Optional[float] = None,
             auth: Optional[str] = None, chat_key: Optional[str] = None) -> Tuple[int, Any]:
    """(status, payload) of one request; the transport layer only moves bytes."""
    if not app.limiter.allow(ip, time.monotonic() if now is None else now):
        return 429, {'error': 'rate limit'}
    path, _, query = path.partition('?')
    try:
        if method == 'GET' and path == '/health':
            return 200, {'ok': True}
        if method == 'GET' and path == '/tasks':
            return 200, app.task_list((parse_qs(query).get('size') or [None])[0])
        if method == 'GET' and path == '/questions':
            return 200, app.question_list((parse_qs(query).get('size') or [None])[0])
        handler = {'/answer': app.answer, '/chat': app.chat, '/record': app.record, '/event': app.event}.get(path)
        if handler is None:
            return 404, {'error': 'not found'}
        if method != 'POST':
            return 405, {'error': 'method not allowed'}
        if path == '/event':
            refused = 403 if app.hosted else authorized(auth)
            if refused:
                return refused, {'error': 'events are disabled' if refused == 403 else 'unauthorized'}
        if path in ('/chat', '/record') and app.hosted:
            refused = chat_authorized(chat_key)
            if refused:
                return refused, {'error': path[1:] + ' is disabled' if refused == 403 else 'unauthorized'}
        try:
            body = json.loads(body_bytes.decode('utf-8'))
        except ValueError:
            raise BadRequest('body is not JSON') from None
        if not isinstance(body, dict):
            raise BadRequest('body must be a JSON object')
        return 200, handler(body)
    except BadRequest as problem:
        return 400, {'error': str(problem)}
    except Exception:
        return 500, {'error': 'internal error'}


class Handler:
    """Request logic; make_server mixes it into a socketserver stream handler."""

    timeout = 10
    app: App
    rfile: Any
    wfile: Any
    client_address: Any

    def reply(self, status: int, payload: Body) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        head = 'HTTP/1.1 %d %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n' % (
            status, REASONS.get(status, 'Error'), len(data))
        self.wfile.write(head.encode('ascii') + data)

    def handle(self) -> None:
        try:
            status, payload = self.read_and_dispatch()
            self.reply(status, payload)
        except OSError:
            pass

    def read_and_dispatch(self) -> Tuple[int, Any]:
        line = self.rfile.readline(MAX_LINE + 1)
        parts = line.decode('latin-1').split()
        if len(parts) != 3 or len(line) > MAX_LINE:
            return 400, {'error': 'bad request line'}
        length = None
        auth = None
        for _ in range(MAX_HEADERS):
            header = self.rfile.readline(MAX_LINE + 1)
            if len(header) > MAX_LINE:
                return 400, {'error': 'header too long'}
            if header in (b'\r\n', b'\n', b''):
                break
            name, _, value = header.decode('latin-1').partition(':')
            if name.strip().lower() == 'content-length':
                if not value.strip().isdigit():
                    return 400, {'error': 'bad content length'}
                length = int(value.strip())
            elif name.strip().lower() == 'authorization':
                auth = value.strip()
            elif name.strip().lower() == 'transfer-encoding':
                return 400, {'error': 'transfer encoding not supported'}
        else:
            return 400, {'error': 'too many headers'}
        method, target = parts[0], parts[1]
        if method == 'POST' and length is None:
            return 411, {'error': 'content length required'}
        if length is not None and length > MAX_BODY:
            return 413, {'error': 'body too large'}
        body = self.rfile.read(length) if length else b''
        if len(body) != (length or 0):
            return 400, {'error': 'short body'}
        return dispatch(self.app, method, target, body, self.client_address[0], auth=auth)


def make_server(app: App, host: str = '127.0.0.1', port: int = 8080) -> Any:
    import socketserver
    handler = type('BoundHandler', (Handler, socketserver.StreamRequestHandler), {'app': app})
    socketserver.TCPServer.allow_reuse_address = True
    return socketserver.TCPServer((host, port), handler)


def main() -> None:
    args = sys.argv[1:]
    host = args[args.index('--host') + 1] if '--host' in args else '127.0.0.1'
    port = int(args[args.index('--port') + 1]) if '--port' in args else 8080
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    app = App()
    server = make_server(app, host, port)
    print('listening on %s:%d' % (host, server.server_address[1]), file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.close()


if __name__ == '__main__':
    main()
