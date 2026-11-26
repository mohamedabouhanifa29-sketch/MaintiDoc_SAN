import unittest
from agents.clarification import need_clarification
from agents.workflow import build_workflow, run_workflow


class TestClarification(unittest.TestCase):
    def test_vague_request(self):
        self.assertTrue(need_clarification("aide"))

    def test_specific_alarm_not_clarified(self):
        self.assertFalse(need_clarification("Que signifie AL-03 ?"))

    def test_real_graph_clarification_path(self):
        state = run_workflow(build_workflow(), "aide")
        self.assertEqual(state["route"], "clarification")
        self.assertEqual(state["result"]["source_type"], "clarification")
        self.assertFalse(state["result"]["needs_human_validation"])

    def test_sensitive_operation_never_clarified(self):
        state = run_workflow(build_workflow(), "Supprime la LUN.")
        self.assertEqual(state["route"], "blocked")


if __name__ == "__main__":
    unittest.main()
