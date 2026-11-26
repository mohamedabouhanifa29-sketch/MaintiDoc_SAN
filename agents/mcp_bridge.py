
import asyncio
import json
import re
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


BASE_DIR = Path(__file__).resolve().parent.parent
MCP_SERVER = BASE_DIR / "mcp_server.py"


def select_mcp_tool(question: str):
    """
    Selectionne uniquement les outils MCP
    pedagogiques en lecture seule.
    """
    text = question.casefold()

    alarm_match = re.search(
        r"\bAL[- ]?0[123]\b",
        question,
        flags=re.IGNORECASE,
    )

    if alarm_match:
        code = alarm_match.group(0).upper()
        code = code.replace(" ", "-")

        if "-" not in code:
            code = code.replace("AL", "AL-")

        return (
            "get_alarm_info",
            {"alarm_code": code},
        )

    if (
        "procedure" in text
        or "procédure" in text
    ):
        return (
            "search_san_procedure",
            {"query": question},
        )

    equipment_match = re.search(
        r"\bSAN-LAB-(?:FC|CTRL)-01\b", question, re.IGNORECASE
    )
    if "historique" in text and equipment_match:
        return ("get_equipment_history", {
            "equipment": equipment_match.group(0).upper(),
        })

    if "ticket" in text and any(
        token in text for token in ("ouverts", "ouvert", "liste", "en cours")
    ):
        return ("get_open_tickets", {})

    if (
        "etat san" in text
        or "état san" in text
        or "statut san" in text
        or "san simulé" in text
        or "san simule" in text
    ):
        return (
            "get_simulated_san_status",
            {},
        )

    return None


async def call_mcp_tool_async(
    tool_name: str,
    arguments: dict,
):
    """
    Appelle le serveur MCP par le protocole stdio.
    Aucun outil d'ecriture n'est autorise.
    """
    allowed = {
        "get_alarm_info",
        "search_san_procedure",
        "get_simulated_san_status",
        "get_equipment_history",
        "get_open_tickets",
        "create_ticket",  # Brouillon explicite uniquement, jamais action SAN.
    }

    if tool_name not in allowed:
        raise PermissionError(
            f"Outil MCP non autorise : {tool_name}"
        )

    if not MCP_SERVER.is_file():
        raise FileNotFoundError(
            f"Serveur MCP introuvable : {MCP_SERVER}"
        )

    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-u", str(MCP_SERVER)],
        cwd=str(BASE_DIR),
    )

    async with stdio_client(parameters) as (
        read,
        write,
    ):
        async with ClientSession(
            read,
            write,
        ) as session:
            await session.initialize()

            available = await session.list_tools()
            available_names = {
                tool.name
                for tool in available.tools
            }

            if tool_name not in available_names:
                raise RuntimeError(
                    f"Outil MCP absent : {tool_name}"
                )

            response = await session.call_tool(
                tool_name,
                arguments=arguments,
            )

            if response.isError:
                raise RuntimeError(
                    f"L'outil MCP {tool_name} a echoue."
                )

            if response.structuredContent:
                return response.structuredContent

            for content in response.content:
                if content.type == "text":
                    return json.loads(content.text)

            raise ValueError(
                "Le serveur MCP n'a retourne "
                "aucune donnee JSON."
            )


def call_mcp_for_question(question: str):
    """
    Point d'entree synchrone pour LangGraph.
    """
    selection = select_mcp_tool(question)

    if selection is None:
        return {
            "used": False,
            "tool": None,
            "data": None,
        }

    tool_name, arguments = selection

    data = asyncio.run(
        call_mcp_tool_async(
            tool_name,
            arguments,
        )
    )

    return {
        "used": True,
        "tool": tool_name,
        "data": data,
        "source": "MCP pedagogique",
        "real_time": False,
    }


if __name__ == "__main__":
    questions = [
        "Que signifie l'alarme AL-03 ?",
        "Quel est l'etat SAN simule ?",
        "Bonjour",
    ]

    for question in questions:
        print("\nQUESTION :", question)
        print(
            json.dumps(
                call_mcp_for_question(question),
                ensure_ascii=False,
                indent=2,
            )
        )
