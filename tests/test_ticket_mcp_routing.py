import unittest
from unittest.mock import patch

from agents import workflow
from agents.mcp_bridge import select_mcp_tool
from agents.source_validation import build_mcp_only_result


class TestTicketMCPRouting(unittest.TestCase):
    def test_tool_selection(self):
        self.assertEqual(select_mcp_tool("Liste des tickets ouverts")[0],
                         "get_open_tickets")
        self.assertEqual(
            select_mcp_tool("Historique du SAN-LAB-FC-01")[0],
            "get_equipment_history",
        )
        # Ne pas creer de ticket sur une commande en langage naturel.
        self.assertIsNone(select_mcp_tool("Cree un nouveau ticket"))

    def test_trusted_mcp_output(self):
        result = {
            "used": True, "tool": "get_open_tickets", "real_time": False,
            "data": {"simulated": True, "tickets": []},
        }
        summary = build_mcp_only_result("Liste des tickets ouverts", result)
        self.assertEqual(summary["source_type"], "mcp_only")
        self.assertEqual(summary["citations"], [])

    def test_reject_untrusted_mcp_output(self):
        result = {
            "used": True, "tool": "get_open_tickets", "real_time": True,
            "data": {"simulated": True, "tickets": []},
        }
        self.assertIsNone(build_mcp_only_result("Liste des tickets ouverts", result))

    def test_graph_skips_rag_for_read_tickets(self):
        result = {
            "used": True, "tool": "get_open_tickets", "real_time": False,
            "data": {"simulated": True, "tickets": []},
        }
        with patch.object(workflow, "call_mcp_for_question", return_value=result):
            graph = workflow.build_workflow()
            state = workflow.run_workflow(graph, "Liste des tickets ouverts")
        self.assertEqual(state["route"], "mcp_only")


if __name__ == "__main__":
    unittest.main()
