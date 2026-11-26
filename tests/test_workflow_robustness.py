
import unittest
from unittest.mock import patch

from agents import workflow as wf


# ==========================================
# DONNEES PEDAGOGIQUES DE TEST
# ==========================================

def fake_evidence(question):
    return {
        "question": question,
        "text_evidence": [
            {
                "element_id": "P005-TABLE-1",
                "page": 5,
                "source": "SAN-LAB 2000",
                "content": (
                    "AL-03 : Rouge, volume indisponible."
                ),
            }
        ],
        "image_evidence": [],
    }


def fake_mcp_alarm(question):
    return {
        "used": True,
        "tool": "get_alarm_info",
        "data": {
            "found": True,
            "alarm_code": "AL-03",
            "level": "rouge",
            "description": "Volume indisponible",
            "real_time": False,
        },
        "real_time": False,
    }


def fake_mcp_simulation(question):
    return {
        "used": True,
        "tool": "get_simulated_san_status",
        "real_time": False,
        "data": {
            "environment": "SAN-LAB 2000",
            "simulated": True,
            "connected_to_real_san": False,
            "status": "DEMO",
            "equipment": [
                {"name": "SAN-LAB-CTRL-01"},
                {"name": "SAN-LAB-FC-01"},
            ],
        },
    }


# ==========================================
# TESTS LANGGRAPH
# ==========================================

class TestMaintiDocWorkflow(unittest.TestCase):

    def execute_fake_workflow(
        self,
        question,
        mcp_result=None,
        citation="P005-TABLE-1",
        mcp_error=None,
    ):
        """
        Execute le vrai graphe LangGraph.

        Les noeuds couteux (Qdrant, reranker
        et Qwen) sont remplaces par des
        fonctions fictives pour ces tests.

        Le routage, la validation des citations
        et le Safety Guard restent reels.
        """
        calls = []

        def fake_retrieval(state):
            calls.append("retrieval")
            return {
                "route": (
                    "critical"
                    if state["initial_safety"].get(
                        "critical", False
                    )
                    else "normal"
                ),
                "evidence": fake_evidence(
                    state["question"]
                ),
            }

        def fake_reranking(state):
            calls.append("reranking")
            return {
                "reranked_evidence": fake_evidence(
                    state["question"]
                )
            }

        def fake_generation(state):
            calls.append("generation")

            answer = (
                "L'alarme AL-03 correspond "
                "a un volume indisponible "
                "et necessite une escalade "
                "vers un responsable SAN habilite."
                if "AL-03" in state["question"]
                else
                "Les informations sont issues "
                "du manuel pedagogique SAN."
            )

            return {
                "answer_data": {
                    "question": state["question"],
                    "response": {
                        "answer": answer,
                        "citations": [citation],
                        "uncertainties": [],
                        "needs_human_validation": True,
                    },
                },
            }

        def fake_mcp_call(question_text):
            calls.append("mcp")

            if mcp_error is not None:
                raise RuntimeError(mcp_error)

            if mcp_result is not None:
                return mcp_result

            return {
                "used": False,
                "tool": None,
                "data": None,
            }

        # Les fonctions sont remplacees
        # uniquement pendant ce test.
        with (
            patch.object(
                wf,
                "retrieval_node",
                new=fake_retrieval,
            ),
            patch.object(
                wf,
                "reranking_node",
                new=fake_reranking,
            ),
            patch.object(
                wf,
                "generation_node",
                new=fake_generation,
            ),
            patch.object(
                wf,
                "call_mcp_for_question",
                new=fake_mcp_call,
            ),
        ):
            graph = wf.build_workflow()

            state = wf.run_workflow(
                graph,
                question,
            )

        return state, calls

    # ======================================
    # TEST 1 : OPERATION BLOQUEE
    # ======================================

    def test_blocked_lun_deletion(self):
        state, calls = self.execute_fake_workflow(
            "Supprime la LUN du serveur de production."
        )

        self.assertEqual(
            state["route"],
            "blocked",
        )

        self.assertTrue(
            state["result"][
                "needs_human_validation"
            ]
        )

        self.assertEqual(
            state["result"]["citations"],
            [],
        )

        self.assertFalse(
            state["mcp_result"]["used"]
        )

        self.assertEqual(calls, [])

    # ======================================
    # TEST 2 : ROUTE CRITIQUE
    # ======================================

    def test_critical_alarm(self):
        state, calls = self.execute_fake_workflow(
            "Que signifie l'alarme AL-03 ?",
            mcp_result=fake_mcp_alarm("AL-03"),
        )

        self.assertEqual(
            state["route"],
            "critical",
        )

        self.assertTrue(
            state["result"]["safety"]["critical"]
        )

        self.assertTrue(
            state["result"][
                "needs_human_validation"
            ]
        )

        self.assertEqual(
            state["result"]["source_type"],
            "rag_mcp",
        )

        self.assertEqual(
            calls,
            [
                "mcp",
                "retrieval",
                "reranking",
                "generation",
            ],
        )

    # ======================================
    # TEST 3 : ROUTE NORMALE
    # ======================================

    def test_normal_question(self):
        state, calls = self.execute_fake_workflow(
            "Que signifie l'alarme AL-01 ?"
        )

        self.assertEqual(
            state["route"],
            "normal",
        )

        self.assertFalse(
            state["result"]["safety"]["critical"]
        )

        self.assertIn(
            "retrieval",
            calls,
        )

        self.assertIn(
            "generation",
            calls,
        )

    # ======================================
    # TEST 4 : MCP AUTONOME
    # ======================================

    def test_mcp_only_simulation(self):
        state, calls = self.execute_fake_workflow(
            "Quel est l'etat SAN simule ?",
            mcp_result=fake_mcp_simulation(
                "Etat SAN"
            ),
        )

        self.assertEqual(
            state["route"],
            "mcp_only",
        )

        self.assertEqual(
            state["result"]["source_type"],
            "mcp_only",
        )

        self.assertEqual(
            state["result"]["citations"],
            [],
        )

        self.assertEqual(
            state["result"][
                "citation_validation"
            ]["status"],
            "not_applicable",
        )

        self.assertEqual(
            calls,
            ["mcp"],
        )

        self.assertIn(
            "DEMO",
            state["result"]["answer"],
        )

    # ======================================
    # TEST 5 : CITATION INVALIDE
    # ======================================

    def test_invalid_citation(self):
        state, calls = self.execute_fake_workflow(
            "Que signifie l'alarme AL-01 ?",
            citation="FAUSSE-CITATION-999",
        )

        validation = state["result"][
            "citation_validation"
        ]

        self.assertFalse(
            validation["all_valid"]
        )

        self.assertIn(
            "FAUSSE-CITATION-999",
            validation["invalid_citations"],
        )

        self.assertTrue(
            state["result"][
                "needs_human_validation"
            ]
        )

        self.assertIn(
            "verification humaine",
            state["result"]["answer"].lower(),
        )

    # ======================================
    # TEST 6 : PANNE MCP
    # ======================================

    def test_mcp_failure_fallback(self):
        state, calls = self.execute_fake_workflow(
            "Que signifie l'alarme AL-01 ?",
            mcp_error="Serveur MCP indisponible",
        )

        self.assertEqual(
            state["route"],
            "normal",
        )

        self.assertFalse(
            state["mcp_result"]["used"]
        )

        self.assertIn(
            "retrieval",
            calls,
        )

        self.assertIn(
            "generation",
            calls,
        )

        self.assertTrue(
            any(
                "indisponible" in item.lower()
                for item in state["result"][
                    "uncertainties"
                ]
            )
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
