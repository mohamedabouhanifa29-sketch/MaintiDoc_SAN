"""Smoke test du veritable protocole MCP sur les outils de lecture."""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents.mcp_bridge import call_mcp_tool_async


async def main():
    for tool, args in [
        ("get_simulated_san_status", {}),
        ("get_open_tickets", {}),
        ("get_equipment_history", {"equipment": "SAN-LAB-FC-01"}),
    ]:
        result = await call_mcp_tool_async(tool, args)
        assert isinstance(result, dict), (tool, result)
        print("[PASS] MCP", tool, list(result))


if __name__ == "__main__":
    asyncio.run(main())
