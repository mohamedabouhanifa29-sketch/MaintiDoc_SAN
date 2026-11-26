
"""
MaintiDoc SAN - Validation des sources RAG / MCP.

Ce module :
- distingue les sources documentaires des outils MCP ;
- valide les donnees de simulation ;
- construit une reponse MCP autonome ;
- ne se connecte a aucun SAN reel ;
- n'execute aucune operation de maintenance.
"""

from typing import Any


def validate_simulation_source(mcp_result: Any) -> dict:
    """
    Valide la provenance et les indicateurs
    de securite d'un resultat MCP simule.
    """

    errors = []

    if not isinstance(mcp_result, dict):
        return {
            "valid": False,
            "errors": ["Resultat MCP invalide."],
        }

    if mcp_result.get("used") is not True:
        errors.append("Aucun outil MCP utilise.")

    if mcp_result.get("tool") != (
        "get_simulated_san_status"
    ):
        errors.append(
            "Outil MCP inattendu."
        )

    if mcp_result.get("error"):
        errors.append(
            "Le serveur MCP a retourne une erreur."
        )

    if mcp_result.get("real_time") is not False:
        errors.append(
            "Absence de confirmation du mode non temps reel."
        )

    data = mcp_result.get("data")

    if not isinstance(data, dict):
        errors.append(
            "Donnees MCP absentes ou invalides."
        )
        return {
            "valid": False,
            "errors": errors,
        }

    if data.get("simulated") is not True:
        errors.append(
            "Simulation non confirmee."
        )

    if data.get("connected_to_real_san") is not False:
        errors.append(
            "Absence de confirmation de deconnexion SAN reel."
        )

    if data.get("status") != "DEMO":
        errors.append(
            "Statut de demonstration inattendu."
        )

    if data.get("environment") != "SAN-LAB 2000":
        errors.append(
            "Environnement pedagogique inattendu."
        )

    equipment = data.get("equipment", [])

    if not isinstance(equipment, list):
        errors.append(
            "Liste des equipements invalide."
        )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "source_type": "mcp_simulation",
        "source_tool": "get_simulated_san_status",
        "real_time": False,
        "operational_status_verified": False,
    }



def build_ticket_mcp_result(mcp_result):
    tool = mcp_result.get("tool")
    if tool not in ("get_open_tickets", "get_equipment_history"):
        return None
    data = mcp_result.get("data")
    if (mcp_result.get("used") is not True
            or mcp_result.get("real_time") is not False
            or not isinstance(data, dict)
            or data.get("simulated") is not True):
        return None
    rows = data.get("tickets")
    if not isinstance(rows, list) or len(rows) > 100:
        return None
    for item in rows:
        if not isinstance(item, dict) or not all(
            isinstance(item.get(k), str) for k in ("id", "status", "severity", "equipment")
        ):
            return None
    summary = ", ".join(
        f"{x['id']} ({x['severity']}, {x['status']})"
        for x in rows[:5]
    ) or "aucun"
    answer = (
        f"Registre fictif SAN-LAB 2000 : {len(rows)} ticket(s) repertorie(s). "
        f"Exemples : {summary}. "
        "Il ne s'agit pas d'un historique d'infrastructure reelle."
    )
    return {
        "answer": answer,
        "citations": [],
        "uncertainties": ["Historique local pedagogique uniquement."],
        "needs_human_validation": False,
        "citation_validation": {
            "valid_citations": [], "invalid_citations": [],
            "all_valid": True, "has_citations": False,
            "status": "not_applicable", "reason": "Donnees MCP locales.",
        },
        "source_validation": {
            "valid": True, "source_type": "mcp_simulation",
            "source_tool": tool, "real_time": False,
        },
        "source_type": "mcp_only",
        "mcp": mcp_result,
        "evidence": {"text_evidence": [], "image_evidence": []},
    }


def build_mcp_only_result(
    question: str,
    mcp_result: dict,
):
    """
    Construit une reponse deterministe pour
    l'outil d'etat SAN simule.

    Retourne None si la question doit continuer
    dans le pipeline RAG habituel.
    """

    if not isinstance(question, str):
        raise ValueError(
            "Question invalide."
        )

    if not isinstance(mcp_result, dict):
        return None

    tickets_result = build_ticket_mcp_result(mcp_result)
    if tickets_result is not None:
        return tickets_result

    if (
        mcp_result.get("tool")
        != "get_simulated_san_status"
    ):
        return None

    verification = validate_simulation_source(
        mcp_result
    )

    if not verification["valid"]:
        return None

    data = mcp_result["data"]
    equipment = data.get("equipment", [])

    # Ne pas transformer le mode DEMO en
    # diagnostic sur la sante de la baie.
    answer = (
        "Selon l'outil MCP pedagogique, "
        "SAN-LAB 2000 est un environnement "
        "fictif en mode DEMO. "
        f"Le catalogue presente "
        f"{len(equipment)} equipement(s) fictif(s). "
        "Le statut DEMO decrit uniquement "
        "le mode de demonstration : il ne "
        "signifie pas que la baie est saine "
        "ou en panne. "
        "Aucune mesure de supervision reelle "
        "n'est disponible. "
        "L'etat operationnel reel du SAN "
        "ne peut donc pas etre confirme."
    )

    return {
        "answer": answer,
        "citations": [],
        "uncertainties": [
            "Aucun etat operationnel reel verifie.",
            "Informations issues d'une simulation.",
        ],
        "needs_human_validation": False,
        "citation_validation": {
            "valid_citations": [],
            "invalid_citations": [],
            "all_valid": True,
            "has_citations": False,
            "status": "not_applicable",
            "reason": "Reponse MCP sans affirmation PDF.",
        },
        "source_validation": verification,
        "source_type": "mcp_only",
        "mcp": mcp_result,
        "evidence": {
            "text_evidence": [],
            "image_evidence": [],
        },
    }


# ==========================================
# TESTS AUTOMATIQUES
# ==========================================

def main():
    simulation = {
        "used": True,
        "tool": "get_simulated_san_status",
        "real_time": False,
        "data": {
            "environment": "SAN-LAB 2000",
            "simulated": True,
            "connected_to_real_san": False,
            "status": "DEMO",
            "equipment": [
                {
                    "name": "SAN-LAB-CTRL-01"
                },
                {
                    "name": "SAN-LAB-FC-01"
                },
            ],
        },
    }

    result = build_mcp_only_result(
        "Quel est l'etat SAN simule ?",
        simulation,
    )

    assert result is not None
    assert result["source_type"] == "mcp_only"
    assert result["citations"] == []
    assert result["source_validation"]["valid"]
    assert result["citation_validation"][
        "status"
    ] == "not_applicable"

    # Une alarme ne doit pas prendre
    # la branche de reponse simulation.
    alarm = {
        "used": True,
        "tool": "get_alarm_info",
        "data": {
            "alarm_code": "AL-03"
        },
    }

    assert build_mcp_only_result(
        "Que signifie AL-03 ?",
        alarm,
    ) is None

    # Une source qui pretend representer
    # un SAN reel ne doit pas etre validee.
    invalid = {
        **simulation,
        "data": {
            **simulation["data"],
            "connected_to_real_san": True,
        },
    }

    assert build_mcp_only_result(
        "Etat SAN simule",
        invalid,
    ) is None

    print("TEST 1 : Source MCP validee")
    print("TEST 2 : Citations PDF non requises")
    print("TEST 3 : AL-03 conserve son parcours RAG")
    print("TEST 4 : Source non simulee rejetee")
    print("TOUS LES TESTS SOURCE VALIDATION : OK")


if __name__ == "__main__":
    main()
