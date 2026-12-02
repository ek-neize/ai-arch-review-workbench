"""Talk to the MCP server over stdio exactly as an AI client would (no LLM needed).

    python -m mcp_server.demo_client

Starts the server as a subprocess, lists its tools, then asks the two demo questions.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def _payload(result) -> dict:
    if getattr(result, "structuredContent", None):
        sc = result.structuredContent
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    return json.loads(result.content[0].text)


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server", "--rebuild"], cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            for t in tools.tools:
                a = t.annotations  # v2 SDK uses snake_case attributes, v1 camelCase
                ro = getattr(a, "read_only_hint", getattr(a, "readOnlyHint", None)) if a else None
                print(f"tool: {t.name}  readOnlyHint={ro}")

            print('\nQ: "Which agents have open high-severity findings?"')
            res = _payload(await session.call_tool("list_open_findings", {"severity": "high"}))
            for f in res["findings"]:
                print(f"  - {f['agent_id']}: {f['criterion']} {f['summary']}  owner={f['technical_owner']}  "
                      f"evidence={f['evidence']['path']}")

            print('\nQ: "Show me complaint-triage-agent\'s review."')
            r = _payload(await session.call_tool("get_asset_review", {"agent_id": "complaint-triage-agent"}))
            print(f"  owner={r['ownership']['technical_owner']} exec={r['ownership']['accountable_executive']}")
            print(f"  checks={r['checks_status']} review={r['review_status']}")
            for e in r["exceptions"]:
                print(f"  exception {e['exception_id']} on {e['criterion']}: overdue={e['overdue']} "
                      f"({e['days_overdue']} days)  evidence={e['evidence']['path']}")
            print(f"  attention: {r['needs_attention']}")


if __name__ == "__main__":
    asyncio.run(main())
