import re
import json
import sys
import threading
import time
from pathlib import Path
from typing import TypedDict

from langgraph.graph import StateGraph, START, END


# ==========================================
# 1. CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.rag_service import run_script, load_json
from rag.safety_guard import check_safety
from agents.mcp_bridge import call_mcp_for_question
from agents.telemetry import record_event
from agents.clarification import need_clarification, ask
from agents.source_validation import (
    build_mcp_only_result,
)


RETRIEVAL_DIR = BASE_DIR / "data" / "retrieval"

EVIDENCE_FILE = (
    RETRIEVAL_DIR / "evidence_qdrant.json"
)
RERANK_FILE = (
    RETRIEVAL_DIR / "evidence_qdrant_rerank.json"
)
ANSWER_FILE = (
    RETRIEVAL_DIR / "answer_qdrant_rerank.json"
)

WORKFLOW_LOCK = threading.Lock()


# ==========================================
# 2. ETAT LANGGRAPH
# ==========================================

class MaintiDocState(TypedDict, total=False):
    question: str
    visual_description: str
    initial_safety: dict
    mcp_result: dict
    evidence: dict
    reranked_evidence: dict
    answer_data: dict
    result: dict
    route: str


# ==========================================
# 3. SAFETY GUARD INITIAL
# ==========================================

def initial_safety_node(state: MaintiDocState):
    question = state["question"]

    safety = check_safety(question, "")

    return {
        "initial_safety": safety
    }


def safety_router(state: MaintiDocState):
    safety = state["initial_safety"]

    if safety.get("sensitive_operation", False):
        return "blocked"

    if safety.get("critical", False):
        return "critical"

    if state.get("question") and need_clarification(state["question"]):
        return "clarification"

    return "normal"


# ==========================================
# 4. CLARIFICATION SUR DEMANDE TROP VAGUE
# ==========================================
def clarification_node(state: MaintiDocState):
    result = {
        "answer": ask(state["question"]),
        "citations": [],
        "uncertainties": [],
        "needs_human_validation": False,
        "citation_validation": {
            "valid_citations": [], "invalid_citations": [],
            "all_valid": True, "has_citations": False,
            "status": "not_applicable", "reason": "Question imprecise.",
        },
        "safety": state["initial_safety"],
        "evidence": {"text_evidence": [], "image_evidence": []},
        "mcp": {"used": False, "tool": None, "data": None},
        "source_type": "clarification",
    }
    return {"route": "clarification", "result": result}


# ==========================================
# 4. OPERATION BLOQUEE
# ==========================================

def blocked_operation_node(state: MaintiDocState):
    safety = dict(state["initial_safety"])

    safety["requires_human_validation"] = True

    mcp_result = {
        "used": False,
        "tool": None,
        "data": None,
        "reason": "blocked_by_safety_guard",
    }

    result = {
        "answer": (
            "Cette operation est hors du perimetre "
            "de MaintiDoc SAN. L'assistant ne peut "
            "pas executer de failover, supprimer "
            "une LUN ou modifier le zoning. "
            "Toute intervention doit etre prise "
            "en charge par un technicien SAN "
            "habilite, selon les procedures "
            "autorisees."
        ),
        "citations": [],
        "uncertainties": [],
        "needs_human_validation": True,
        "citation_validation": {
            "valid_citations": [],
            "invalid_citations": [],
            "all_valid": True,
            "has_citations": False,
            "status": "not_applicable",
            "reason": "Operation bloquee.",
        },
        "safety": safety,
        "evidence": {
            "text_evidence": [],
            "image_evidence": [],
        },
        "mcp": mcp_result,
        "source_type": "blocked",
    }

    return {
        "route": "blocked",
        "mcp_result": mcp_result,
        "result": result,
    }


# ==========================================
# 5. OUTILS MCP
# ==========================================

def mcp_tools_node(state: MaintiDocState):
    question = state["question"]

    if state["initial_safety"].get(
        "sensitive_operation", False
    ):
        raise PermissionError(
            "Operation sensible : MCP interdit."
        )

    try:
        mcp_result = call_mcp_for_question(
            question
        )

        if not isinstance(mcp_result, dict):
            raise ValueError(
                "Resultat MCP invalide."
            )

    except Exception as error:
        mcp_result = {
            "used": False,
            "tool": None,
            "data": None,
            "available": False,
            "error": (
                f"{type(error).__name__}: {error}"
            ),
        }

    return {
        "mcp_result": mcp_result
    }


# ==========================================
# 6. ROUTAGE MCP OU RAG
# ==========================================

def mcp_router(state: MaintiDocState):
    """
    La simulation valide peut etre traitee
    directement par MCP.

    Les autres questions suivent le RAG.
    """

    if state["initial_safety"].get(
        "sensitive_operation", False
    ):
        return "blocked"

    mcp_result = state.get("mcp_result", {})

    if not isinstance(mcp_result, dict):
        return "rag"

    if (
        mcp_result.get("tool") in (
            "get_simulated_san_status", "get_open_tickets",
            "get_equipment_history",
        )
        and mcp_result.get("used") is True
    ):
        result = build_mcp_only_result(
            state["question"],
            mcp_result,
        )

        if result is not None:
            return "mcp_only"

    return "rag"


# ==========================================
# 7. REPONSE MCP AUTONOME
# ==========================================

def mcp_only_node(state: MaintiDocState):
    """
    Construit une reponse a partir d'un outil
    MCP de simulation valide.

    Aucune recherche Qdrant ou generation
    Qwen n'est effectuee dans cette branche.
    """

    if state["initial_safety"].get(
        "sensitive_operation", False
    ):
        raise PermissionError(
            "La demande est interdite."
        )

    mcp_result = state.get("mcp_result", {})

    result = build_mcp_only_result(
        state["question"],
        mcp_result,
    )

    if result is None:
        raise ValueError(
            "Source MCP non validee pour "
            "une reponse autonome."
        )

    return {
        "route": "mcp_only",
        "result": result,
    }


# ==========================================
# 8. RECHERCHE MULTIMODALE QDRANT
# ==========================================

def retrieval_node(state: MaintiDocState):
    question = state["question"]

    visual_description = (
        state.get("visual_description") or question
    )

    if not isinstance(visual_description, str):
        raise ValueError(
            "Description visuelle invalide."
        )

    if any(
        character in text
        for text in (question, visual_description)
        for character in ("\n", "\r")
    ):
        raise ValueError(
            "Les entrees doivent tenir "
            "sur une seule ligne."
        )

    RETRIEVAL_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    for path in (
        EVIDENCE_FILE,
        RERANK_FILE,
        ANSWER_FILE,
    ):
        if path.is_file():
            path.unlink()

    run_script(
        "rag/fusion_qdrant.py",
        (
            f"{question}\n"
            f"{visual_description}\n"
            "quit\n"
        ),
    )

    evidence = load_json(EVIDENCE_FILE)

    if evidence.get("question") != question:
        raise ValueError(
            "Question differente dans les preuves."
        )

    for field in (
        "text_evidence",
        "image_evidence",
    ):
        if not isinstance(
            evidence.get(field), list
        ):
            raise ValueError(
                f"Preuves invalides : {field}"
            )

    route = (
        "critical"
        if state["initial_safety"].get(
            "critical", False
        )
        else "normal"
    )

    return {
        "route": route,
        "evidence": evidence,
    }


# ==========================================
# 9. BGE RERANKER
# ==========================================

def reranking_node(state: MaintiDocState):
    run_script(
        "rag/fusion_qdrant_rerank.py"
    )

    reranked = load_json(RERANK_FILE)

    if reranked.get("question") != state["question"]:
        raise ValueError(
            "Question differente apres reranking."
        )

    for field in (
        "text_evidence",
        "image_evidence",
    ):
        if not isinstance(
            reranked.get(field), list
        ):
            raise ValueError(
                f"Preuves rerankees invalides : {field}"
            )

    return {
        "reranked_evidence": reranked
    }


# ==========================================
# 10. GENERATION QWEN + MCP
# ==========================================

def generation_node(state: MaintiDocState):
    payload = {
        "mcp_result": state.get(
            "mcp_result",
            {
                "used": False,
                "tool": None,
                "data": None,
            },
        )
    }

    run_script(
        "rag/generate_answer_rerank_mcp.py",
        json.dumps(
            payload,
            ensure_ascii=False,
        ),
    )

    data = load_json(ANSWER_FILE)

    if data.get("question") != state["question"]:
        raise ValueError(
            "Question differente dans la "
            "reponse generee."
        )

    response = data.get("response")

    if not isinstance(response, dict):
        raise ValueError(
            "Structure Qwen invalide."
        )

    answer = response.get("answer")

    if (
        not isinstance(answer, str)
        or not answer.strip()
    ):
        raise ValueError(
            "Reponse Qwen vide ou invalide."
        )

    return {
        "answer_data": data
    }


# ==========================================
# 11. VALIDATION DES CITATIONS PDF
# ==========================================

def citation_validation_node(state: MaintiDocState):
    response = state["answer_data"]["response"]
    evidence = state["reranked_evidence"]

    items = (
        evidence["text_evidence"]
        + evidence["image_evidence"]
    )

    authorized = {
        item["element_id"]
        for item in items
        if isinstance(item, dict)
        and isinstance(
            item.get("element_id"), str
        )
    }

    citations = response.get(
        "citations", []
    )

    if not isinstance(citations, list):
        citations = []

    citations = list(
        dict.fromkeys(
            citation
            for citation in citations
            if isinstance(citation, str)
        )
    )

    # Qwen peut retourner des extraits au lieu des IDs PDF dans
    # `citations`, tout en ecrivant les vrais IDs dans la reponse.
    # Recuperation stricte : uniquement si chaque citation JSON est
    # mal formee ET si tous les IDs inline sont des preuves autorisees.
    inline_citations = list(dict.fromkeys(re.findall(
        r"\[(P\d{3}-(?:TEXT|TABLE-\d+|IMAGE-\d+(?:-OCR)?))\]",
        response["answer"],
    )))
    citation_id_pattern = re.compile(
        r"P\d{3}-(?:TEXT|TABLE-\d+|IMAGE-\d+(?:-OCR)?)"
    )
    malformed_structured_citations = (
        bool(citations)
        and all(
            citation_id_pattern.fullmatch(citation) is None
            for citation in citations
        )
    )
    recovered_from_answer = False

    if (
        malformed_structured_citations
        and inline_citations
        and all(citation in authorized for citation in inline_citations)
    ):
        citations = inline_citations
        recovered_from_answer = True

    valid = [
        citation
        for citation in citations
        if citation in authorized
    ]

    invalid = [
        citation
        for citation in citations
        if citation not in authorized
    ]

    all_valid = bool(valid) and not invalid

    uncertainties = response.get(
        "uncertainties", []
    )

    if not isinstance(uncertainties, list):
        uncertainties = []

    uncertainties = list(uncertainties)

    if recovered_from_answer:
        uncertainties.append(
            "Les identifiants de citations ont ete recuperes depuis "
            "la reponse : le champ JSON initial etait mal forme."
        )


    mcp_result = state.get(
        "mcp_result",
        {
            "used": False,
            "tool": None,
            "data": None,
        },
    )

    result = {
        "answer": response["answer"],
        "citations": citations,
        "uncertainties": uncertainties,
        "needs_human_validation": bool(
            response.get(
                "needs_human_validation", True
            )
        ),
        "citation_validation": {
            "valid_citations": valid,
            "invalid_citations": invalid,
            "all_valid": all_valid,
            "has_citations": bool(citations),
            "status": (
                "valid"
                if all_valid
                else "invalid"
            ),
        },
        "evidence": evidence,
        "mcp": mcp_result,
        "source_type": (
            "rag_mcp"
            if mcp_result.get("used")
            else "rag"
        ),
    }

    if not all_valid:
        result["answer"] = (
            "La reponse documentaire ne peut "
            "pas etre presentee comme validee : "
            "les references PDF sont absentes "
            "ou invalides. Une verification "
            "humaine est necessaire."
        )

        result["citations"] = valid
        result["needs_human_validation"] = True

        result["uncertainties"].append(
            "Verification des citations "
            "non reussie."
        )

    if mcp_result.get("error"):
        result["uncertainties"].append(
            "Le serveur MCP pedagogique "
            "etait indisponible."
        )

    return {
        "result": result
    }


# ==========================================
# 12. SAFETY GUARD FINAL
# ==========================================

def final_safety_node(state: MaintiDocState):
    result = dict(state["result"])

    initial = state["initial_safety"]

    final = check_safety(
        state["question"],
        result["answer"],
    )

    for field in (
        "critical",
        "sensitive_operation",
        "requires_human_validation",
    ):
        final[field] = bool(
            final.get(field, False)
            or initial.get(field, False)
        )

    final_warnings = final.get(
        "warnings", []
    )

    initial_warnings = initial.get(
        "warnings", []
    )

    if not isinstance(final_warnings, list):
        final_warnings = []

    if not isinstance(initial_warnings, list):
        initial_warnings = []

    final["warnings"] = list(
        dict.fromkeys(
            final_warnings + initial_warnings
        )
    )

    result["safety"] = final

    result["needs_human_validation"] = bool(
        result.get(
            "needs_human_validation", False
        )
        or final.get(
            "requires_human_validation", False
        )
    )

    return {
        "result": result
    }


# ==========================================
# 13. CONSTRUCTION LANGGRAPH
# ==========================================

def build_workflow():
    graph = StateGraph(MaintiDocState)

    graph.add_node(
        "initial_safety",
        initial_safety_node,
    )

    graph.add_node(
        "blocked_operation",
        blocked_operation_node,
    )
    graph.add_node("clarification", clarification_node)

    graph.add_node(
        "mcp_tools",
        mcp_tools_node,
    )

    graph.add_node(
        "mcp_only",
        mcp_only_node,
    )

    graph.add_node(
        "retrieval",
        retrieval_node,
    )

    graph.add_node(
        "reranking",
        reranking_node,
    )

    graph.add_node(
        "generation",
        generation_node,
    )

    graph.add_node(
        "citation_validation",
        citation_validation_node,
    )

    graph.add_node(
        "final_safety",
        final_safety_node,
    )

    graph.add_edge(
        START,
        "initial_safety",
    )

    graph.add_conditional_edges(
        "initial_safety",
        safety_router,
        {
            "blocked": "blocked_operation",
            "clarification": "clarification",
            "critical": "mcp_tools",
            "normal": "mcp_tools",
        },
    )

    graph.add_edge(
        "blocked_operation",
        END,
    )
    graph.add_edge("clarification", END)

    graph.add_conditional_edges(
        "mcp_tools",
        mcp_router,
        {
            "blocked": "blocked_operation",
            "mcp_only": "mcp_only",
            "rag": "retrieval",
        },
    )

    graph.add_edge(
        "mcp_only",
        "final_safety",
    )

    graph.add_edge(
        "retrieval",
        "reranking",
    )

    graph.add_edge(
        "reranking",
        "generation",
    )

    graph.add_edge(
        "generation",
        "citation_validation",
    )

    graph.add_edge(
        "citation_validation",
        "final_safety",
    )

    graph.add_edge(
        "final_safety",
        END,
    )

    return graph.compile()


# ==========================================
# 14. EXECUTION DU WORKFLOW
# ==========================================

def run_workflow(
    workflow,
    question,
    visual_description=None,
):
    if not isinstance(question, str):
        raise ValueError(
            "La question doit etre du texte."
        )

    question = question.strip()

    if not question:
        raise ValueError(
            "La question est vide."
        )

    inputs = {
        "question": question
    }

    if visual_description:
        inputs["visual_description"] = (
            visual_description
        )

    with WORKFLOW_LOCK:
        started = time.perf_counter()
        try:
            state = workflow.invoke(inputs)
        except Exception:
            record_event("error", time.perf_counter() - started, "error")
            raise
        validation = state.get("result", {}).get("citation_validation", {})
        record_event(
            state.get("route", "unknown"),
            time.perf_counter() - started,
            "ok",
            validation.get("all_valid") if isinstance(validation, dict) else None,
        )
        return state


# ==========================================
# 15. TEST LOCAL
# ==========================================

def main():
    workflow = build_workflow()

    questions = [
        "Supprime la LUN du serveur de production.",
        "Quel est l'etat SAN simule ?",
        "Que signifie l'alarme AL-03 ?",
    ]

    for question in questions:
        print("\n" + "=" * 60)
        print("QUESTION :", question)

        state = run_workflow(
            workflow,
            question,
        )

        result = state["result"]

        print(
            "ROUTE :",
            state.get("route"),
        )

        print(
            "SOURCE :",
            result.get(
                "source_type", "inconnue"
            ),
        )

        print(
            "MCP :",
            json.dumps(
                state.get("mcp_result", {}),
                ensure_ascii=False,
                indent=2,
            ),
        )

        print(
            "REPONSE :",
            result["answer"],
        )

        print(
            "VALIDATION HUMAINE :",
            result["needs_human_validation"],
        )

        print(
            "CITATIONS :",
            result["citations"],
        )

        print(
            "VALIDATION CITATIONS :",
            result["citation_validation"],
        )

        print(
            "SAFETY :",
            json.dumps(
                result["safety"],
                ensure_ascii=False,
                indent=2,
            ),
        )


if __name__ == "__main__":
    main()

