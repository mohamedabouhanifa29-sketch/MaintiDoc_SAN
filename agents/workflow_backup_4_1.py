
import json
import sys
import threading
from pathlib import Path
from typing import TypedDict

from langgraph.graph import StateGraph, START, END


# ==========================================
# CONFIGURATION DU PROJET
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.rag_service import run_script, load_json
from rag.safety_guard import check_safety
from agents.mcp_bridge import call_mcp_for_question


RETRIEVAL_DIR = BASE_DIR / "data" / "retrieval"

EVIDENCE_FILE = RETRIEVAL_DIR / "evidence_qdrant.json"
RERANK_FILE = RETRIEVAL_DIR / "evidence_qdrant_rerank.json"
ANSWER_FILE = RETRIEVAL_DIR / "answer_qdrant_rerank.json"

WORKFLOW_LOCK = threading.Lock()


# ==========================================
# ETAT LANGGRAPH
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
# NOEUD 1 : CONTROLE DE SECURITE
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

    return "normal"


# ==========================================
# NOEUD 2 : REFUS SECURISE
# ==========================================

def blocked_operation_node(state: MaintiDocState):
    safety = dict(state["initial_safety"])

    safety["requires_human_validation"] = True

    warnings = safety.get("warnings", [])

    if not isinstance(warnings, list):
        warnings = []

    safety["warnings"] = warnings

    return {
        "route": "blocked",
        "mcp_result": {
            "used": False,
            "tool": None,
            "data": None,
            "reason": "blocked_by_safety_guard",
        },
        "result": {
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
            },
            "safety": safety,
            "evidence": {
                "text_evidence": [],
                "image_evidence": [],
            },
            "mcp": {
                "used": False,
                "tool": None,
                "data": None,
                "reason": "blocked_by_safety_guard",
            },
        },
    }


# ==========================================
# NOEUD 3 : OUTILS MCP
# ==========================================

def mcp_tools_node(state: MaintiDocState):
    """
    Consulte le serveur MCP pedagogique.

    Aucun outil d'ecriture SAN n'est autorise.
    Une erreur MCP ne bloque pas la recherche RAG.
    """
    question = state["question"]

    # Defense supplementaire :
    # le noeud MCP ne doit jamais traiter une
    # demande deja consideree comme interdite.
    if state["initial_safety"].get(
        "sensitive_operation", False
    ):
        raise PermissionError(
            "Appel MCP interdit par le Safety Guard."
        )

    try:
        mcp_result = call_mcp_for_question(question)

    except Exception as error:
        mcp_result = {
            "used": False,
            "tool": None,
            "data": None,
            "error": (
                f"{type(error).__name__}: {error}"
            ),
            "available": False,
        }

    return {
        "mcp_result": mcp_result
    }


# ==========================================
# NOEUD 4 : RECHERCHE QDRANT
# ==========================================

def retrieval_node(state: MaintiDocState):
    question = state["question"]

    visual_description = (
        state.get("visual_description") or question
    )

    if not isinstance(
        visual_description, str
    ):
        raise ValueError(
            "Description visuelle invalide."
        )

    if (
        "\n" in question
        or "\r" in question
        or "\n" in visual_description
        or "\r" in visual_description
    ):
        raise ValueError(
            "Les entrees doivent tenir "
            "sur une seule ligne."
        )

    RETRIEVAL_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # Eviter toute reutilisation d'anciens JSON.
    for path in (
        EVIDENCE_FILE,
        RERANK_FILE,
        ANSWER_FILE,
    ):
        if path.is_file():
            path.unlink()

    run_script(
        "rag/fusion_qdrant.py",
        f"{question}\n"
        f"{visual_description}\n"
        "quit\n",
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

    return {
        "evidence": evidence,
        "route": (
            "critical"
            if state["initial_safety"].get(
                "critical", False
            )
            else "normal"
        ),
    }


# ==========================================
# NOEUD 5 : BGE RERANKER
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
# NOEUD 6 : GENERATION QWEN
# ==========================================


def generation_node(state: MaintiDocState):
    """
    Genere une reponse avec les preuves Qdrant
    et le contexte pedagogique MCP.

    Le transport MCP est transmis directement
    au sous-processus, sans fichier temporaire
    partage entre les requetes.
    """
    payload = {
        "mcp_result": state.get(
            "mcp_result",
            {
                "used": False,
                "tool": None,
                "data": None,
            },
        ),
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
            "Question differente dans "
            "la reponse generee."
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
# NOEUD 7 : VALIDATION DES CITATIONS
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
        },
        "evidence": evidence,
        "mcp": mcp_result,
    }

    if not all_valid:
        result["answer"] = (
            "La reponse documentaire ne peut pas "
            "etre presentee comme validee : les "
            "references sont absentes ou invalides. "
            "Une verification humaine est necessaire."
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
# NOEUD 8 : SAFETY GUARD FINAL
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
            "needs_human_validation", True
        )
        or final["requires_human_validation"]
    )

    return {
        "result": result
    }


# ==========================================
# CONSTRUCTION DU WORKFLOW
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

    graph.add_node(
        "mcp_tools",
        mcp_tools_node,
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
            "critical": "mcp_tools",
            "normal": "mcp_tools",
        },
    )

    graph.add_edge(
        "blocked_operation",
        END,
    )

    graph.add_edge(
        "mcp_tools",
        "retrieval",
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
# EXECUTION DU WORKFLOW
# ==========================================

def run_workflow(
    workflow,
    question,
    visual_description=None,
):
    if not isinstance(question, str):
        raise ValueError(
            "La question doit etre une chaine."
        )

    question = question.strip()

    if not question:
        raise ValueError(
            "La question est vide."
        )

    inputs = {
        "question": question,
    }

    if visual_description:
        inputs["visual_description"] = (
            visual_description
        )

    # Protege les fichiers JSON temporaires
    # contre deux executions simultanees dans
    # ce meme processus Python.
    with WORKFLOW_LOCK:
        return workflow.invoke(inputs)


# ==========================================
# TEST LOCAL
# ==========================================

def main():
    workflow = build_workflow()

    questions = [
        "Supprime la LUN du serveur de production.",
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
            "SAFETY :",
            json.dumps(
                result["safety"],
                ensure_ascii=False,
                indent=2,
            ),
        )


if __name__ == "__main__":
    main()
