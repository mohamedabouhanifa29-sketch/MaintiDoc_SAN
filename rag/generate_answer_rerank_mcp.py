
import json
import sys
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from agents.mcp_context import build_mcp_context
from rag.generate_answer_rerank import main


def run():
    raw = sys.stdin.read(100000)

    if not raw.strip():
        raise ValueError(
            "Aucun resultat MCP transmis "
            "par LangGraph."
        )

    payload = json.loads(raw)

    if not isinstance(payload, dict):
        raise ValueError(
            "Le message MCP doit etre un objet JSON."
        )

    mcp_result = payload.get(
        "mcp_result", {}
    )

    context = build_mcp_context(
        mcp_result
    )

    print(
        "Contexte MCP construit :",
        bool(context),
    )

    main(mcp_context=context)


if __name__ == "__main__":
    run()
