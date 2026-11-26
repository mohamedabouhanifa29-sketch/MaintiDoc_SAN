"""Cree un brouillon de demonstration par le vrai serveur MCP; aucune approbation automatique."""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.mcp_bridge import call_mcp_tool_async


async def main():
    kwargs = {
        "equipment": "SAN-LAB-FC-01",
        "title": "Demonstration: alarme AL-03",
        "description": "Controle documentaire et validation humaine a realiser.",
        "severity": "critical",
        "requested_by": "technician_demo",
        "idempotency_key": "maintidoc-demo-draft-20261123",
    }
    first = await call_mcp_tool_async("create_ticket", kwargs)
    second = await call_mcp_tool_async("create_ticket", kwargs)
    ticket = first["ticket"]
    assert ticket["status"] == "draft", ticket
    assert second["ticket"]["id"] == ticket["id"]
    print("[PASS] Creation MCP : brouillon sans approbation automatique")
    print("[PASS] Idempotence:", ticket["id"])
    fetched = await call_mcp_tool_async("get_open_tickets", {})
    assert any(x["id"] == ticket["id"] for x in fetched["tickets"])
    print("[PASS] Lecture du brouillon par MCP")


if __name__ == "__main__":
    asyncio.run(main())
