"""MCP server over stdio (newline-delimited JSON-RPC 2.0), standard library only: python3 -m renewal.mcp_server --size 1000."""
from __future__ import annotations

import json
import os
import sys

from . import tools
from .live import open_state

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, Optional, TextIO

    from .live import State

VERSIONS = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05']
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = ('1000', '10000')
COMMON = {'org': {'type': 'string'}, 'viewer': {'type': 'string'}, 'task': {'type': 'string'},
          'at': {'type': 'string', 'description': 'ISO clock of the question, e.g. 2026-12-14T16:12+05:30'}}


def folder_of(size: str) -> str:
    if size not in SIZES:
        raise ValueError('size must be 1000 or 10000')
    return os.path.join(ROOT, 'challenge', 'data', size, 'renewal')


def schema(name: str) -> Dict[str, Any]:
    props = dict(COMMON)
    required = ['org', 'viewer', 'task', 'at']
    if name == 'evidence':
        props['record_id'] = {'type': 'string'}
        required.append('record_id')
    return {'type': 'object', 'properties': props, 'required': required, 'additionalProperties': False}


def tool_list() -> Dict[str, Any]:
    return {'tools': [{'name': n, 'description': tools.DOCS[n], 'inputSchema': schema(n), 'annotations': {'readOnlyHint': True}}
                      for n in tools.TOOLS]}


def error(rid: Any, code: int, message: str) -> Dict[str, Any]:
    return {'jsonrpc': '2.0', 'id': rid, 'error': {'code': code, 'message': message}}


def call_tool(state: State, params: Dict[str, Any]) -> Dict[str, Any]:
    name = params.get('name')
    args = params.get('arguments') or {}
    if name not in tools.TOOLS:
        raise KeyError(name)
    for field in schema(name)['required']:
        if not isinstance(args.get(field), str):
            return {'content': [{'type': 'text', 'text': 'missing or invalid argument: ' + field}], 'isError': True}
    try:
        ctx = tools.Ctx(state, args['org'], args['viewer'], args['task'], args['at'])
    except ValueError:
        return {'content': [{'type': 'text', 'text': 'invalid argument: at'}], 'isError': True}
    result = tools.call(ctx, name, args.get('record_id'))
    return {'content': [{'type': 'text', 'text': json.dumps(result, ensure_ascii=False)}], 'structuredContent': result, 'isError': False}


def handle(state: State, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The response to one JSON-RPC message, or None for a notification."""
    rid = message.get('id')
    method = message.get('method')
    params = message.get('params') or {}
    if rid is None:
        return None
    if method == 'initialize':
        asked = params.get('protocolVersion')
        return {'jsonrpc': '2.0', 'id': rid, 'result': {
            'protocolVersion': asked if asked in VERSIONS else VERSIONS[0],
            'capabilities': {'tools': {'listChanged': False}},
            'serverInfo': {'name': 'renewal', 'version': '1.0.0'}}}
    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': rid, 'result': {}}
    if method == 'tools/list':
        return {'jsonrpc': '2.0', 'id': rid, 'result': tool_list()}
    if method == 'tools/call':
        try:
            return {'jsonrpc': '2.0', 'id': rid, 'result': call_tool(state, params)}
        except KeyError:
            return error(rid, -32602, 'unknown tool')
    return error(rid, -32601, 'method not found')


def serve(state: State, source: TextIO, sink: TextIO) -> None:
    for line in source:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
            reply = handle(state, message) if isinstance(message, dict) else error(None, -32600, 'invalid request')
        except ValueError:
            reply = error(None, -32700, 'parse error')
        except Exception:
            reply = error(message.get('id') if isinstance(message, dict) else None, -32603, 'internal error')
        if reply is not None:
            sink.write(json.dumps(reply, ensure_ascii=False) + '\n')
            sink.flush()


def main() -> None:
    size = sys.argv[sys.argv.index('--size') + 1] if '--size' in sys.argv else '1000'
    try:
        state = open_state(folder_of(size), None)
    except (OSError, ValueError) as problem:
        sys.exit('mcp_server: ' + repr(problem))
    try:
        serve(state, sys.stdin, sys.stdout)
    finally:
        state.close()


if __name__ == '__main__':
    main()
