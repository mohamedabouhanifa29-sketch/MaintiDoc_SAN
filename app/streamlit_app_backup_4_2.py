
import json
import sys
from pathlib import Path

import streamlit as st


# ==========================================
# CONFIGURATION DU PROJET
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from agents.workflow import (
    build_workflow,
    run_workflow,
)


st.set_page_config(
    page_title="MaintiDoc SAN",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def get_workflow():
    return build_workflow()


# ==========================================
# DESIGN
# ==========================================

st.markdown(
    """
    <style>
    .stApp {
        background-color: #0e1525;
        color: #f1f5f9;
    }

    [data-testid="stSidebar"] {
        background-color: #151f32;
    }

    .block-container {
        max-width: 1350px;
        padding-top: 2rem;
        padding-bottom: 3rem;
    }

    [data-testid="stChatMessage"] {
        background-color: #18253a;
        border: 1px solid #293d59;
        border-radius: 14px;
        padding: 14px;
    }

    [data-testid="stExpander"] {
        border: 1px solid #34425a;
        border-radius: 10px;
    }

    h1, h2, h3 {
        color: #f1f5f9;
    }

    .mcp-label {
        color: #94a3b8;
        font-size: 0.85rem;
        margin-bottom: 4px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==========================================
# SESSION
# ==========================================

if "messages" not in st.session_state:
    st.session_state.messages = []


# ==========================================
# OUTILS GENERAUX
# ==========================================

def format_content(content):
    if isinstance(content, str):
        return content

    return json.dumps(
        content,
        ensure_ascii=False,
        indent=2,
    )


def safe_image_path(raw_path):
    if not raw_path:
        return None

    root = (
        BASE_DIR / "data" / "extracted" / "images"
    ).resolve()

    try:
        path = Path(raw_path)

        if not path.is_absolute():
            path = BASE_DIR / path

        path = path.resolve()

        if not path.is_relative_to(root):
            return None

        if path.suffix.lower() not in {
            ".png",
            ".jpg",
            ".jpeg",
            ".webp",
        }:
            return None

        return path if path.is_file() else None

    except (OSError, TypeError, ValueError):
        return None


def get_evidence_items(result):
    evidence = result.get("evidence", {})

    if not isinstance(evidence, dict):
        return []

    texts = evidence.get("text_evidence", [])
    images = evidence.get("image_evidence", [])

    if not isinstance(texts, list):
        texts = []

    if not isinstance(images, list):
        images = []

    return texts + images


# ==========================================
# SAFETY GUARD
# ==========================================

def show_safety(result):
    safety = result.get("safety")

    if not isinstance(safety, dict):
        st.warning(
            "Controle Safety Guard indisponible."
        )
        return

    if safety.get("critical"):
        st.error(
            "🚨 ALERTE CRITIQUE\n\n"
            "Escalade prioritaire vers un "
            "responsable SAN habilite."
        )

    if safety.get("sensitive_operation"):
        st.error(
            "⛔ OPERATION HORS PERIMETRE\n\n"
            "Aucun failover, aucune suppression "
            "de LUN et aucune modification "
            "du zoning ne sont autorises "
            "depuis MaintiDoc."
        )

    warnings = safety.get("warnings", [])

    if not isinstance(warnings, list):
        warnings = []

    for warning in dict.fromkeys(warnings):
        st.warning(str(warning))

    with st.expander(
        "🛡️ Details du controle de securite"
    ):
        st.write(
            "Situation critique :",
            safety.get("critical", False),
        )

        st.write(
            "Operation sensible :",
            safety.get(
                "sensitive_operation", False
            ),
        )

        st.write(
            "Validation requise :",
            safety.get(
                "requires_human_validation",
                False,
            ),
        )

        st.caption(
            "Controle effectue : "
            + str(
                safety.get(
                    "checked_at",
                    "Non renseigne",
                )
            )
        )


# ==========================================
# OUTILS MCP
# ==========================================

def show_mcp(result):
    """
    Affiche les donnees MCP separement
    des citations documentaires Qdrant.

    Les informations MCP restent
    pedagogiques et non temps reel.
    """
    st.markdown("### 🔌 Outils MCP consultés")

    mcp_result = result.get("mcp")

    if not isinstance(mcp_result, dict):
        st.info(
            "Aucune information MCP disponible "
            "pour cette reponse."
        )
        return

    if mcp_result.get("reason") == (
        "blocked_by_safety_guard"
    ):
        st.info(
            "Aucun outil MCP appele : "
            "la demande a ete bloquee "
            "par le Safety Guard."
        )
        return

    if mcp_result.get("error"):
        st.warning(
            "Le serveur MCP pedagogique "
            "etait indisponible. "
            "La recherche documentaire "
            "a continue sans ses donnees."
        )

        with st.expander(
            "Details de l'indisponibilite MCP"
        ):
            st.code(
                str(mcp_result["error"])
            )

        return

    if not mcp_result.get("used", False):
        st.info(
            "Aucun outil MCP necessaire "
            "pour cette question."
        )
        return

    tool = mcp_result.get(
        "tool",
        "Outil inconnu",
    )

    data = mcp_result.get("data", {})

    if not isinstance(data, dict):
        st.warning(
            "Le serveur MCP a retourne "
            "des donnees inattendues."
        )
        return

    with st.container(border=True):
        st.markdown("**Consultation MCP effectuée**")

        st.write("Outil appelé :", tool)

        st.caption(
            "Source : catalogue MCP pedagogique. "
            "Aucune mesure SAN en temps reel."
        )

        # ----------------------------------
        # OUTIL 1 : INFORMATION ALARME
        # ----------------------------------

        if tool == "get_alarm_info":
            if not data.get("found", False):
                st.warning(
                    "Alarme absente du "
                    "catalogue pedagogique."
                )

                st.write(
                    "Code recherche :",
                    data.get("alarm_code", "?"),
                )
                return

            col1, col2 = st.columns(2)

            with col1:
                st.metric(
                    "Code d'alarme",
                    data.get(
                        "alarm_code", "Inconnu"
                    ),
                )

            with col2:
                st.metric(
                    "Niveau",
                    str(
                        data.get(
                            "level", "Inconnu"
                        )
                    ).capitalize(),
                )

            st.markdown("**Description**")

            st.write(
                data.get(
                    "description",
                    "Non renseignee.",
                )
            )

            st.markdown(
                "**Consigne pedagogique**"
            )

            st.write(
                data.get(
                    "action",
                    "Aucune consigne disponible.",
                )
            )

            if str(
                data.get("level", "")
            ).lower() == "rouge":
                st.error(
                    "Alarme critique : "
                    "escalade prioritaire "
                    "vers un responsable SAN."
                )

        # ----------------------------------
        # OUTIL 2 : PROCEDURES
        # ----------------------------------

        elif tool == "search_san_procedure":
            procedures = data.get(
                "results", []
            )

            if not isinstance(procedures, list):
                procedures = []

            st.write(
                "Procedures trouvees :",
                len(procedures),
            )

            if not procedures:
                st.info(
                    "Aucune procedure correspondante "
                    "dans le catalogue MCP."
                )

            for procedure in procedures:
                if not isinstance(
                    procedure, dict
                ):
                    continue

                title = procedure.get(
                    "title",
                    "Procedure sans titre",
                )

                with st.expander(
                    f"📄 {title}"
                ):
                    st.write(
                        "Identifiant :",
                        procedure.get(
                            "id", "Inconnu"
                        ),
                    )

                    st.write(
                        procedure.get(
                            "description",
                            "Aucune description.",
                        )
                    )

            st.caption(
                "Ces descriptions ne remplacent "
                "pas les procedures detaillees "
                "du manuel SAN."
            )

        # ----------------------------------
        # OUTIL 3 : ETAT SAN SIMULE
        # ----------------------------------

        elif tool == "get_simulated_san_status":
            simulated = data.get(
                "simulated", False
            )

            connected = data.get(
                "connected_to_real_san", True
            )

            if simulated and not connected:
                st.info(
                    "Environnement de demonstration : "
                    "aucun equipement SAN reel "
                    "n'est interroge."
                )
            else:
                st.warning(
                    "Le caractere simule "
                    "des donnees n'a pas "
                    "ete confirme."
                )

            col1, col2 = st.columns(2)

            with col1:
                st.metric(
                    "Environnement",
                    data.get(
                        "environment", "Inconnu"
                    ),
                )

            with col2:
                st.metric(
                    "Statut",
                    data.get(
                        "status", "Inconnu"
                    ),
                )

            equipment = data.get(
                "equipment", []
            )

            if isinstance(equipment, list):
                st.markdown(
                    "**Equipements fictifs**"
                )

                for item in equipment:
                    if not isinstance(item, dict):
                        continue

                    with st.expander(
                        item.get(
                            "name",
                            "Equipement",
                        )
                    ):
                        st.write(
                            "Type :",
                            item.get(
                                "type", "Inconnu"
                            ),
                        )

                        st.write(
                            "Statut :",
                            item.get(
                                "status", "Inconnu"
                            ),
                        )

            if data.get("warning"):
                st.warning(
                    data["warning"]
                )

        # ----------------------------------
        # FORMAT GENERIQUE
        # ----------------------------------

        else:
            st.json(data)

    with st.expander(
        "🔎 Donnees MCP brutes"
    ):
        st.json(data)

    st.caption(
        "Les informations MCP ne sont pas "
        "des citations documentaires. "
        "Les sources PDF sont presentees "
        "separement ci-dessous."
    )


# ==========================================
# SOURCES DOCUMENTAIRES
# ==========================================

def show_sources(result):
    citations = result.get(
        "citations", []
    )

    if not isinstance(citations, list):
        citations = []

    evidence_items = get_evidence_items(
        result
    )

    evidence_by_id = {
        item["element_id"]: item
        for item in evidence_items
        if isinstance(item, dict)
        and isinstance(
            item.get("element_id"), str
        )
    }

    st.markdown(
        "### 📚 Sources documentaires"
    )

    if not citations:
        if result.get(
            "safety", {}
        ).get("sensitive_operation"):
            st.info(
                "Aucune citation : "
                "la demande a ete bloquee."
            )
        else:
            st.warning(
                "Aucune citation declaree."
            )
        return

    for citation in dict.fromkeys(
        citations
    ):
        item = evidence_by_id.get(
            citation
        )

        if item is None:
            st.warning(
                f"{citation} : reference absente "
                "des preuves disponibles."
            )
            continue

        page = item.get("page", "?")

        source = item.get(
            "source",
            "Document inconnu",
        )

        content = item.get("content")

        image_path = safe_image_path(
            item.get("path")
        )

        with st.expander(
            f"📄 {citation} — Page {page}"
        ):
            st.caption(
                f"Document : {source}"
            )

            if content is not None:
                if isinstance(
                    content,
                    (list, dict),
                ):
                    st.json(content)
                else:
                    st.text(
                        format_content(content)
                    )

            if image_path:
                st.image(
                    str(image_path),
                    caption=(
                        f"{citation} — Page {page}"
                    ),
                    width="stretch",
                )

            if (
                content is None
                and image_path is None
            ):
                st.info(
                    "Contenu indisponible."
                )


# ==========================================
# PREUVES VISUELLES
# ==========================================

def show_images(result):
    evidence = result.get(
        "evidence", {}
    )

    if not isinstance(evidence, dict):
        evidence = {}

    images = evidence.get(
        "image_evidence", []
    )

    if not isinstance(images, list):
        images = []

    st.markdown(
        "### 🖼️ Preuves visuelles"
    )

    if not images:
        st.info(
            "Aucune preuve visuelle retrouvee."
        )
        return

    displayed = 0

    for item in images:
        if not isinstance(item, dict):
            continue

        path = safe_image_path(
            item.get("path")
        )

        if path is None:
            continue

        displayed += 1

        reference = item.get(
            "element_id",
            "Inconnue",
        )

        page = item.get(
            "page", "?"
        )

        with st.expander(
            f"🖼️ {reference} — Page {page}"
        ):
            st.image(
                str(path),
                caption=(
                    f"Preuve visuelle {reference}"
                ),
                width="stretch",
            )

    if displayed == 0:
        st.warning(
            "Fichiers images introuvables "
            "ou non autorises."
        )


# ==========================================
# INCERTITUDES
# ==========================================

def show_uncertainties(result):
    uncertainties = result.get(
        "uncertainties", []
    )

    if not isinstance(
        uncertainties, list
    ):
        uncertainties = []

    if uncertainties:
        with st.expander(
            "⚠️ Limites et incertitudes"
        ):
            for item in uncertainties:
                st.write(
                    f"- {item}"
                )


# ==========================================
# REPONSE COMPLETE
# ==========================================

def show_answer(result):
    show_safety(result)

    st.markdown(
        "### 🤖 Reponse MaintiDoc"
    )

    st.markdown(
        result.get(
            "answer",
            "Aucune reponse disponible.",
        )
    )

    validation = result.get(
        "citation_validation", {}
    )

    if not isinstance(validation, dict):
        validation = {}

    is_blocked = bool(
        result.get(
            "safety", {}
        ).get(
            "sensitive_operation",
            False,
        )
    )

    if (
        not is_blocked
        and not validation.get(
            "all_valid", False
        )
    ):
        st.error(
            "Les citations documentaires "
            "necessitent une verification."
        )

    # Nouveau : resultat du noeud MCP.
    show_mcp(result)

    # Sources provenant uniquement de Qdrant.
    show_sources(result)

    show_images(result)

    show_uncertainties(result)

    if result.get(
        "needs_human_validation",
        True,
    ):
        st.warning(
            "🔒 Validation humaine requise "
            "avant toute action concernee."
        )

    st.caption(
        "MaintiDoc utilise un manuel pedagogique "
        "fictif. Aucun diagnostic en temps reel "
        "n'est confirme. Aucune operation SAN "
        "n'est executee depuis cette interface."
    )


# ==========================================
# NAVIGATION
# ==========================================

with st.sidebar:
    st.title(
        "🛠️ MaintiDoc SAN"
    )

    st.caption(
        "Assistant intelligent de maintenance"
    )

    st.divider()

    page = st.radio(
        "Navigation",
        [
            "Assistant IA",
            "Documents",
            "Historique",
            "Evaluation",
        ],
    )

    st.divider()

    if st.button(
        "➕ Nouvelle conversation",
        width="stretch",
    ):
        st.session_state.messages = []
        st.rerun()

    st.divider()

    st.markdown(
        "### ⚙️ Configuration"
    )

    st.caption(
        "Modele : Qwen 3.5:4b"
    )

    st.caption(
        "Vector DB : Qdrant"
    )

    st.caption(
        "Embeddings : BGE-M3 + CLIP"
    )

    st.caption(
        "Reranking : BGE Reranker"
    )

    st.divider()

    st.markdown(
        "### 🔌 MCP"
    )

    st.caption(
        "Protocole : MCP stdio"
    )

    st.caption(
        "Outils : 3 en lecture seule"
    )

    st.caption(
        "Donnees : pedagogiques"
    )

    st.caption(
        "Connexion SAN reel : aucune"
    )

    st.divider()

    st.markdown(
        "### 🛡️ Securite"
    )

    st.caption(
        "Safety Guard : integre"
    )

    st.caption(
        "Validation humaine : active"
    )

    st.caption(
        "Actions SAN : non executees"
    )

    st.divider()

    st.markdown(
        "### 🔗 Orchestration"
    )

    st.caption(
        "Framework : LangGraph"
    )

    st.caption(
        "Workflow : 8 noeuds"
    )

    st.caption(
        "Execution : locale"
    )


# ==========================================
# ASSISTANT IA
# ==========================================

if page == "Assistant IA":
    st.title(
        "Assistant de maintenance SAN"
    )

    st.caption(
        "Recherche documentaire multimodale "
        "avec LangGraph, MCP, Qdrant, "
        "BGE et Qwen."
    )

    st.divider()

    # Historique de la conversation.
    for message in st.session_state.messages:
        with st.chat_message(
            message["role"]
        ):
            if message["role"] == "assistant":
                show_answer(
                    message["result"]
                )
            else:
                st.markdown(
                    message["content"]
                )

    question = st.chat_input(
        "Pose une question sur la maintenance SAN..."
    )

    if question:
        question = question.strip()

        if question:
            st.session_state.messages.append({
                "role": "user",
                "content": question,
            })

            with st.chat_message("user"):
                st.markdown(question)

            with st.chat_message("assistant"):
                with st.spinner(
                    "LangGraph : controle de securite, "
                    "MCP, recherche Qdrant, reranking "
                    "et generation Qwen..."
                ):
                    try:
                        workflow = get_workflow()

                        state = run_workflow(
                            workflow,
                            question,
                        )

                        result = state["result"]

                        if not isinstance(
                            result, dict
                        ):
                            raise ValueError(
                                "Resultat LangGraph invalide."
                            )

                    except Exception as error:
                        st.error(
                            "Le workflow LangGraph "
                            "a rencontre une erreur."
                        )

                        st.code(
                            str(error)
                        )

                    else:
                        st.session_state.messages.append({
                            "role": "assistant",
                            "result": result,
                        })

                        show_answer(
                            result
                        )


# ==========================================
# DOCUMENTS
# ==========================================

elif page == "Documents":
    st.title(
        "📄 Documents techniques"
    )

    documents_dir = (
        BASE_DIR / "data" / "documents"
    )

    if documents_dir.is_dir():
        pdf_files = sorted(
            documents_dir.glob("*.pdf")
        )

        if pdf_files:
            st.metric(
                "Documents disponibles",
                len(pdf_files),
            )

            for pdf in pdf_files:
                with st.container(
                    border=True
                ):
                    st.write(
                        f"📄 {pdf.name}"
                    )

                    st.caption(
                        f"Taille : "
                        f"{pdf.stat().st_size / 1024:.1f} Ko"
                    )
        else:
            st.info(
                "Aucun PDF trouve."
            )
    else:
        st.info(
            "Dossier documentaire introuvable."
        )


# ==========================================
# HISTORIQUE
# ==========================================

elif page == "Historique":
    st.title(
        "🕘 Historique des conversations"
    )

    conversations = [
        message
        for message in st.session_state.messages
        if message["role"] == "assistant"
    ]

    st.metric(
        "Reponses generees",
        len(conversations),
    )

    if not conversations:
        st.info(
            "Aucune conversation "
            "dans cette session."
        )

    for index, message in enumerate(
        conversations,
        1,
    ):
        with st.container(
            border=True
        ):
            st.markdown(
                f"### Conversation {index}"
            )

            show_answer(
                message["result"]
            )

            st.divider()

    st.caption(
        "Historique temporaire de la session. "
        "Aucun stockage permanent."
    )


# ==========================================
# EVALUATION
# ==========================================

elif page == "Evaluation":
    st.title(
        "📊 Evaluation du systeme RAG"
    )

    metrics_file = (
        BASE_DIR
        / "data"
        / "evaluation"
        / "metrics.json"
    )

    if metrics_file.is_file():
        try:
            data = json.loads(
                metrics_file.read_text(
                    encoding="utf-8"
                )
            )

            st.markdown(
                "### Resultats des evaluations"
            )

            st.json(data)

        except (
            json.JSONDecodeError,
            OSError,
        ) as error:
            st.error(
                "Impossible de lire les metriques."
            )

            st.code(
                str(error)
            )
    else:
        st.info(
            "Aucune metrique disponible."
        )
