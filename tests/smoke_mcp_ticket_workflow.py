"""Parcours LangGraph + MCP reels pour le registre de tickets."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.workflow import build_workflow, run_workflow

g = build_workflow()
for question in ("Liste des tickets ouverts", "Historique du SAN-LAB-FC-01"):
    state = run_workflow(g, question)
    assert state["route"] == "mcp_only", (question, state.get("route"))
    assert state["result"]["citation_validation"]["status"] == "not_applicable"
    assert state["result"]["source_type"] == "mcp_only"
    print("[PASS] RAG evite, MCP utilise :", question)
