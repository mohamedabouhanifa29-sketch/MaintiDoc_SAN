
from mcp.server.fastmcp import FastMCP

# Serveur pedagogique, sans connexion a un SAN reel.
mcp = FastMCP("MaintiDoc SAN")


ALARMS = {
    "AL-01": {
        "level": "orange",
        "description": "Chemin Fibre Channel degrade",
        "action": "Consulter la procedure documentee et faire verifier la situation par un technicien habilite.",
    },
    "AL-02": {
        "level": "prealerte",
        "description": "Prealerte concernant un disque",
        "action": "Demander une validation humaine avant toute intervention.",
    },
    "AL-03": {
        "level": "rouge",
        "description": "Volume indisponible",
        "action": "Escalade prioritaire vers un responsable SAN habilite.",
    },
}


PROCEDURES = [
    {
        "id": "PROC-AL-01",
        "title": "Analyse de l'alarme AL-01",
        "description": "Consulter les informations du chemin Fibre Channel degrade.",
    },
    {
        "id": "PROC-AL-02",
        "title": "Analyse de l'alarme AL-02",
        "description": "Signaler une prealerte disque et solliciter une validation humaine.",
    },
    {
        "id": "PROC-AL-03",
        "title": "Gestion de l'alarme AL-03",
        "description": "Escalader prioritairement un volume indisponible vers un responsable SAN habilite.",
    },
]


@mcp.tool()
def get_alarm_info(alarm_code: str) -> dict:
    """Consulte une alarme du catalogue pedagogique SAN."""
    code = alarm_code.strip().upper()

    alarm = ALARMS.get(code)

    if alarm is None:
        return {
            "found": False,
            "alarm_code": code,
            "message": "Alarme absente du catalogue pedagogique.",
        }

    return {
        "found": True,
        "alarm_code": code,
        **alarm,
        "source_type": "catalogue_pedagogique",
        "real_time": False,
    }


@mcp.tool()
def search_san_procedure(query: str) -> dict:
    """Recherche des descriptions de procedures pedagogiques."""
    search = query.strip().casefold()

    if not search:
        return {
            "query": query,
            "results": [],
            "message": "La recherche est vide.",
        }

    results = [
        procedure
        for procedure in PROCEDURES
        if search in (
            procedure["id"] + " "
            + procedure["title"] + " "
            + procedure["description"]
        ).casefold()
    ]

    return {
        "query": query,
        "results": results,
        "source_type": "catalogue_pedagogique",
        "note": "Ces descriptions ne remplacent pas les procedures du manuel source.",
    }


@mcp.tool()
def get_simulated_san_status() -> dict:
    """Retourne un etat SAN fictif, jamais un etat reel."""
    return {
        "environment": "SAN-LAB 2000",
        "simulated": True,
        "connected_to_real_san": False,
        "status": "DEMO",
        "equipment": [
            {
                "name": "SAN-LAB-CTRL-01",
                "type": "Controleur fictif",
                "status": "simulation uniquement",
            },
            {
                "name": "SAN-LAB-FC-01",
                "type": "Chemin Fibre Channel fictif",
                "status": "simulation uniquement",
            },
        ],
        "warning": (
            "Aucune mesure en temps reel. "
            "Aucune commande SAN n'est disponible."
        ),
    }

# Simulation locale, ne consulte ni ne modifie aucun equipement SAN reel.
from agents.ticket_store import (
    get_equipment_history as _history,
    get_open_tickets as _tickets,
    create_ticket as _draft,
)


@mcp.tool()
def get_equipment_history(equipment: str) -> dict:
    """Historique local des tickets de l'equipement fictif."""
    return _history(equipment)


@mcp.tool()
def get_open_tickets(equipment: str = "") -> dict:
    """Tickets pedagogiques, lecture seule."""
    return {"simulated": True, "tickets": _tickets(equipment or None)}


@mcp.tool()
def create_ticket(equipment: str, title: str, description: str,
                  severity: str, requested_by: str, idempotency_key: str) -> dict:
    """Brouillon uniquement. Ne valide ni n'execute aucune intervention SAN."""
    return {"simulated": True, "ticket": _draft(
        equipment, title, description, severity, requested_by, idempotency_key)}


if __name__ == "__main__":
    # Communication MCP locale via stdin/stdout.
    mcp.run(transport="stdio")
