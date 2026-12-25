"""Real MCP stdio discovery and optional read-only UE connection check."""
import argparse
import json
import os
import sys
from pathlib import Path
import anyio
from mcp import StdioServerParameters, types
from mcp.client.session import ClientSession
from mcp.client.stdio import stdio_client


def _is_error(result):
    return bool(getattr(result, 'is_error', getattr(result, 'isError', False)))


def _parse_payload(result):
    sc = getattr(result, 'structured_content', None)
    if sc is None:
        sc = getattr(result, 'structuredContent', None)
    if isinstance(sc, dict):
        return sc
    return json.loads(result.content[0].text)


async def check(config, connect, client_name='nodeforge-ai-check', client_version='1.0.0'):
    root = Path(__file__).resolve().parents[1]
    server = StdioServerParameters(command=sys.executable,
        args=[str(root / 'Scripts/NodeForgeMcp.py'), '--config', str(config)], cwd=str(root),
        env={**{k: v for k, v in os.environ.items() if k != 'NODEFORGE_GITHUB_TOKEN'},
             'PYTHONPATH': '', 'PYTHONHOME': '', 'PYTHONIOENCODING': 'utf-8'})
    info = types.Implementation(name=client_name, version=client_version)
    async with stdio_client(server) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream, read_timeout_seconds=30, client_info=info) as session:
            initialized = await session.initialize()
            tools = await session.list_tools()

            async def call_raw(name, arguments):
                res = await session.call_tool(name, arguments)
                return res, _parse_payload(res)

            async def call(name, arguments):
                res, value = await call_raw(name, arguments)
                if _is_error(res) or value.get('status') not in ('passed', 'connected', 'finished'):
                    raise RuntimeError('MCP check failed: ' + json.dumps(value, ensure_ascii=False))
                return value

            docs = await call('nodeforge_docs_index', {})
            page = await call('nodeforge_docs_read', {'pageId': 'AiQuickStart'})
            result = {
                'status': 'passed',
                'stdioDiscovery': 'passed',
                'protocolVersion': getattr(initialized, 'protocol_version', getattr(initialized, 'protocolVersion', None)),
                'toolCount': len(tools.tools),
                'bundleId': docs['manifest']['bundleId'],
                'binarySha256': docs['manifest']['binarySha256'],
                'python': sys.executable,
                'documentRead': page['pageId'],
                'connection': 'notRequested',
                'assetWrites': False,
            }
            exit_code = 0
            if connect:
                res_conn, connected = await call_raw('nodeforge_connect', {})
                if _is_error(res_conn) or connected.get('status') != 'connected':
                    result.update(
                        status='discoveryOnly',
                        connection=connected.get('status', 'notConnected'),
                        connectionReason=connected.get('reason'),
                        candidates=connected.get('candidates', []),
                    )
                    exit_code = 2
                else:
                    handle = connected['handle']
                    try:
                        state = await call('nodeforge_editor_getState', {'handle': handle, 'arguments': {}})
                        native_state = state.get('nativeSummary', {}).get('response', {}).get('result', {})
                        if state.get('cliExitCode') != 0 or native_state.get('identity') != connected['identity']:
                            raise RuntimeError('Read-only native state identity/exit mismatch')
                        result.update(
                            connection='connected',
                            identity=connected['identity'],
                            readOnlyStateStatus=state['status'],
                            connectedClients=native_state.get('clients', []),
                        )
                    finally:
                        _, disc = await call_raw('nodeforge_disconnect', {'handle': handle})
                        result['disconnected'] = bool(disc.get('released'))
            print(json.dumps(result, ensure_ascii=False))
            return exit_code


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--connect', action='store_true')
    parser.add_argument('--client-name', default='nodeforge-ai-check')
    parser.add_argument('--client-version', default='1.0.0')
    args = parser.parse_args()
    raise SystemExit(anyio.run(check, Path(args.config), args.connect, args.client_name, args.client_version))
