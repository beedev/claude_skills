#!/usr/bin/env python3
"""Read-only connectivity check using local Claude wiring; never print credentials or project data."""
import asyncio
import json
from pathlib import Path
import re
import sys
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():
    config = json.loads((Path.home() / '.claude.json').read_text())['mcpServers']['codeloom']
    async with streamablehttp_client(config['url'], headers=config.get('headers'),
                                    timeout=15, sse_read_timeout=30) as (read, write, _):
        async with ClientSession(read, write) as client:
            await client.initialize()
            listing = await client.list_tools()
            names = {tool.name for tool in listing.tools}
            expected = {'codeloom_list_projects', 'codeloom_get_project_intel', 'codeloom_list_mvps'}
            print('CodeLoom MCP initialized; advertised tools:', len(names))
            print('Status/resume capability names present:', sorted(names & expected))
            missing = sorted(expected - names)
            if missing:
                print('Missing required capabilities:', missing)
                return 2
            result = await client.call_tool('codeloom_list_projects', {})
            print('Read-only list_projects:', 'ERROR' if result.isError else 'OK')
            # Check schemas, not project contents or credentials, for future dispatch.
            for tool in listing.tools:
                if tool.name in expected:
                    print(tool.name, 'required arguments:', tool.inputSchema.get('required', []))
            return 1 if result.isError else 0


if __name__ == '__main__':
    try:
        sys.exit(asyncio.run(main()))
    except Exception as exc:
        # Transport errors can embed request details; emit only exception classes.
        def kinds(error):
            status = getattr(getattr(error, 'response', None), 'status_code', None)
            label = type(error).__name__ + (f' HTTP {status}' if status else '')
            return [label] + [k for child in getattr(error, 'exceptions', []) for k in kinds(child)]
        print('CodeLoom connectivity failed:', ', '.join(kinds(exc)))
        sys.exit(1)
