"""WSGI entry for the hosted API: every path is rewritten here by vercel.json."""
from __future__ import annotations

import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ['RENEWAL_HOME'] = os.path.join(tempfile.gettempdir(), 'renewal-home')

from renewal import server  # noqa: E402

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

DEFAULT_DAILY_USD = 0.50
_app: Optional[server.App] = None


def get_app() -> server.App:
    """The hosted App, created once per process on first use."""
    global _app
    if _app is None:
        _app = server.App(overlay_root=os.path.join(tempfile.gettempdir(), 'renewal-overlay'),
                          daily_usd=float(os.environ.get('RENEWAL_DAILY_USD', DEFAULT_DAILY_USD)), hosted=True)
    return _app


def client_ip(environ: Dict[str, Any]) -> str:
    forwarded = environ.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip()
    return forwarded or environ.get('REMOTE_ADDR', '')


def path_of(environ: Dict[str, Any]) -> str:
    query = environ.get('QUERY_STRING', '')
    return environ.get('PATH_INFO', '/') + ('?' + query if query else '')


def read_body(environ: Dict[str, Any], method: str) -> Tuple[int, bytes]:
    """(0, body) or (error status, empty); the body is capped at server.MAX_BODY."""
    raw = environ.get('CONTENT_LENGTH', '').strip()
    if not raw:
        return (411, b'') if method == 'POST' else (0, b'')
    if not raw.isdigit():
        return 400, b''
    length = int(raw)
    if length > server.MAX_BODY:
        return 413, b''
    body = environ['wsgi.input'].read(length) if length else b''
    return (0, body) if len(body) == length else (400, b'')


def app(environ: Dict[str, Any], start_response: Callable[..., Any]) -> Iterable[bytes]:
    method = environ.get('REQUEST_METHOD', 'GET')
    refused, body = read_body(environ, method)
    if refused:
        status, payload = refused, {'error': server.REASONS[refused].lower()}
    else:
        status, payload = server.dispatch(get_app(), method, path_of(environ), body, client_ip(environ),
                                          chat_key=environ.get('HTTP_X_RENEWAL_KEY'))
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    start_response('%d %s' % (status, server.REASONS.get(status, 'Error')),
                   [('Content-Type', 'application/json'), ('Content-Length', str(len(data))), ('Cache-Control', 'no-store')])
    return [data]
