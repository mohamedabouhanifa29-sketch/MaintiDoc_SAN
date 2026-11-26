
import json
import sys
from pathlib import Path

import streamlit as st


# ==========================================
# 1. CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from agents.workflow import build_workflow, run_workflow
from agents.auth_local import authenticate, user_count, allowed
from agents.telemetry import stats as runtime_stats
from agents.ticket_store import get_open_tickets, approve_ticket, audit_events
from agents.ocr_review import source_entries, ocr_entries, read_reviews, submit_review, approved_transcriptions
from agents.mcp_bridge import call_mcp_tool_async
import asyncio
import uuid


st.set_page_config(
    page_title="MaintiDoc SAN",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# Connexion locale obligatoire avant la lecture des documents et outils.
if "auth_user" not in st.session_state:
    st.session_state.auth_user = None

if user_count() == 0:
    st.title("MaintiDoc SAN — Initialisation")
    st.error("Aucun compte. Dans PowerShell, execute : python agents/auth_local.py init-admin")
    st.stop()

if st.session_state.auth_user is None:
    st.title("MaintiDoc SAN — Connexion")
    with st.form("login_form"):
        login = st.text_input("Identifiant")
        password = st.text_input("Mot de passe", type="password")
        submitted = st.form_submit_button("Se connecter")
    if submitted:
        user = authenticate(login, password)
        if user:
            st.session_state.auth_user = user
            # Le secret initial est efface des la premiere connexion reussie.
            (BASE_DIR / 'data' / 'private' / 'first_login.txt').unlink(missing_ok=True)
            st.rerun()
        else:
            st.error("Identifiants incorrects.")
    st.stop()

CURRENT_USER = st.session_state.auth_user
CURRENT_ROLE = CURRENT_USER["role"]


@st.cache_resource
def get_workflow():
    return build_workflow()


# ==========================================
# 2. DESIGN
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
    </style>
    """,
    unsafe_allow_html=True,
)


# ==========================================
# 3. SESSION
# ==========================================

if "messages" not in st.session_state:
    st.session_state.messages = []


# ==========================================
# 4. OUTILS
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
        path = Path(raw_path.replace("\\", "/"))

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

    except (TypeError, ValueError, OSError):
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


def is_blocked(result):
    safety = result.get("safety", {})

    return (
        result.get("source_type") == "blocked"
        or (
            isinstance(safety, dict)
            and bool(safety.get("sensitive_operation"))
        )
    )


# ==========================================
# 5. SAFETY GUARD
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

    for warning in dict.fromkeys(
        str(item) for item in warnings
    ):
        st.warning(warning)

    with st.expander(
        "🛡️ Details du controle de securite"
    ):
        st.write(
            "Situation critique :",
            safety.get("critical", False),
        )

        st.write(
            "Operation sensible :",
            safety.get("sensitive_operation", False),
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
# 6. RESULTATS MCP
# ==========================================

def show_mcp(result):
    st.markdown("### 🔌 Outils MCP consultés")

    mcp_result = result.get("mcp")

    if not isinstance(mcp_result, dict):
        st.info(
            "Aucune information MCP disponible "
            "pour cette reponse."
        )
        return

    if (
        mcp_result.get("reason")
        == "blocked_by_safety_guard"
    ):
        st.info(
            "Aucun outil MCP appele : "
            "la demande a ete bloquee "
            "par le Safety Guard."
        )
        return

    if mcp_result.get("error"):
        st.warning(
            "Serveur MCP pedagogique indisponible. "
            "La recherche documentaire a continue."
        )

        with st.expander("Details de l'erreur MCP"):
            st.code(str(mcp_result["error"]))

        return

    if not mcp_result.get("used", False):
        st.info(
            "Aucun outil MCP utilise "
            "pour cette question."
        )
        return

    tool = mcp_result.get("tool", "Inconnu")
    data = mcp_result.get("data", {})

    if not isinstance(data, dict):
        st.warning("Donnees MCP invalides.")
        return

    with st.container(border=True):
        st.markdown("**Consultation MCP effectuée**")

        st.write("Outil appele :", tool)

        st.caption(
            "Catalogue pedagogique en lecture seule. "
            "Aucune mesure SAN en temps reel."
        )

        if tool == "get_alarm_info":
            if not data.get("found"):
                st.warning(
                    "Alarme absente du catalogue."
                )
            else:
                col1, col2 = st.columns(2)

                with col1:
                    st.metric(
                        "Code d'alarme",
                        data.get("alarm_code", "?"),
                    )

                with col2:
                    st.metric(
                        "Niveau",
                        str(
                            data.get("level", "?")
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
                        "Non renseignee.",
                    )
                )

                if (
                    str(data.get("level", "")).lower()
                    == "rouge"
                ):
                    st.error(
                        "Alarme critique : escalade "
                        "prioritaire vers un "
                        "responsable SAN habilite."
                    )

        elif tool == "search_san_procedure":
            procedures = data.get("results", [])

            if not isinstance(procedures, list):
                procedures = []

            st.write(
                "Procedures trouvees :",
                len(procedures),
            )

            if not procedures:
                st.info(
                    "Aucune procedure trouvee "
                    "dans le catalogue MCP."
                )

            for procedure in procedures:
                if not isinstance(procedure, dict):
                    continue

                with st.expander(
                    "📄 " + str(
                        procedure.get(
                            "title",
                            "Procedure",
                        )
                    )
                ):
                    st.write(
                        "ID :",
                        procedure.get("id", "?"),
                    )
                    st.write(
                        procedure.get(
                            "description",
                            "Aucune description.",
                        )
                    )

        elif tool == "get_simulated_san_status":
            simulated = data.get("simulated") is True
            disconnected = (
                data.get("connected_to_real_san")
                is False
            )

            if simulated and disconnected:
                st.info(
                    "Environnement de demonstration : "
                    "aucun equipement SAN reel "
                    "n'est interroge."
                )
            else:
                st.warning(
                    "Le caractere fictif des donnees "
                    "n'a pas pu etre confirme."
                )

            col1, col2 = st.columns(2)

            with col1:
                st.metric(
                    "Environnement",
                    data.get("environment", "?"),
                )

            with col2:
                st.metric(
                    "Mode",
                    data.get("status", "?"),
                )

            equipment = data.get("equipment", [])

            if not isinstance(equipment, list):
                equipment = []

            st.markdown("**Equipements fictifs**")

            if not equipment:
                st.info(
                    "Aucun equipement fictif declare."
                )

            for item in equipment:
                if not isinstance(item, dict):
                    continue

                with st.expander(
                    str(item.get("name", "Equipement"))
                ):
                    st.write(
                        "Type :",
                        item.get("type", "Inconnu"),
                    )
                    st.write(
                        "Statut :",
                        item.get("status", "Inconnu"),
                    )

            if data.get("warning"):
                st.warning(str(data["warning"]))

        else:
            st.json(data)

    with st.expander("🔎 Donnees MCP brutes"):
        st.json(data)

    st.caption(
        "Les donnees MCP sont distinctes "
        "des citations PDF du manuel."
    )


# ==========================================
# 7. SOURCES DOCUMENTAIRES
# ==========================================

def show_sources(result):
    st.markdown("### 📚 Sources documentaires")

    validation = result.get(
        "citation_validation", {}
    )

    if not isinstance(validation, dict):
        validation = {}

    # Une clarification ne necessite aucune preuve.
    if result.get("source_type") == "clarification":
        st.info("Precise ta question pour lancer une recherche documentaire.")
        return

    # CORRECTION 1 :
    # Une reponse uniquement MCP ne doit pas
    # demander de citation PDF.
    if result.get("source_type") == "mcp_only":
        st.info(
            "Sources PDF non applicables : "
            "reponse issue de l'outil "
            "MCP pedagogique."
        )
        return

    if is_blocked(result):
        st.info(
            "Aucune citation documentaire : "
            "demande bloquee par le Safety Guard."
        )
        return

    citations = result.get("citations", [])

    if not isinstance(citations, list):
        citations = []

    if not citations:
        st.warning(
            "Aucune citation documentaire fournie."
        )
        return

    evidence_by_id = {
        item["element_id"]: item
        for item in get_evidence_items(result)
        if isinstance(item, dict)
        and isinstance(item.get("element_id"), str)
    }

    for citation in dict.fromkeys(citations):
        item = evidence_by_id.get(citation)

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
            st.caption(f"Document : {source}")

            if content is not None:
                if isinstance(content, (dict, list)):
                    st.json(content)
                else:
                    st.text(format_content(content))

            if image_path:
                st.image(
                    str(image_path),
                    caption=(
                        f"{citation} — Page {page}"
                    ),
                    width="stretch",
                )

            if content is None and image_path is None:
                st.info("Contenu indisponible.")


# ==========================================
# 8. PREUVES VISUELLES
# ==========================================

def show_images(result):
    st.markdown("### 🖼️ Preuves visuelles")

    evidence = result.get("evidence", {})

    if not isinstance(evidence, dict):
        evidence = {}

    images = evidence.get("image_evidence", [])

    if not isinstance(images, list):
        images = []

    # Ne pas afficher une absence de preuves
    # comme une erreur pour MCP seul ou blocked.
    if not images:
        if result.get("source_type") == "clarification":
            st.caption("Aucune recherche lancee avant clarification.")
        elif result.get("source_type") == "mcp_only":
            st.caption(
                "Images PDF non applicables "
                "a cette reponse MCP."
            )
        elif is_blocked(result):
            st.caption(
                "Aucune recherche d'image : "
                "demande bloquee."
            )
        else:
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

        page = item.get("page", "?")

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
# 9. INCERTITUDES
# ==========================================

def show_uncertainties(result):
    uncertainties = result.get(
        "uncertainties", []
    )

    if not isinstance(uncertainties, list):
        return

    # CORRECTION 2 :
    # Texte brut pour eviter les symboles
    # Markdown isoles "-" ou "*".
    cleaned = [
        str(item).strip()
        for item in uncertainties
        if isinstance(item, str)
        and item.strip()
    ]

    if not cleaned:
        return

    with st.expander("⚠️ Limites et incertitudes"):
        for index, item in enumerate(cleaned, 1):
            st.text(f"{index}. {item}")


# ==========================================
# 10. REPONSE COMPLETE
# ==========================================

def show_answer(result):
    if not isinstance(result, dict):
        st.error("Reponse invalide.")
        return

    show_safety(result)

    st.markdown("### 🤖 Reponse MaintiDoc")

    st.markdown(
        str(
            result.get(
                "answer",
                "Aucune reponse disponible.",
            )
        )
    )

    validation = result.get(
        "citation_validation", {}
    )

    if not isinstance(validation, dict):
        validation = {}

    # Les citations PDF ne sont pas exigees
    # pour mcp_only ou blocked.
    if (
        not is_blocked(result)
        and result.get("source_type") != "mcp_only"
        and not validation.get("all_valid", False)
    ):
        st.error(
            "Les citations documentaires "
            "necessitent une verification."
        )

    show_mcp(result)
    show_sources(result)
    show_images(result)
    show_uncertainties(result)

    if result.get(
        "needs_human_validation", True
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
# 11. NAVIGATION
# ==========================================

with st.sidebar:
    st.title("🛠️ MaintiDoc SAN")

    st.caption(
        "Assistant intelligent de maintenance"
    )
    st.caption(f"Connecte : {CURRENT_USER['username']} — {CURRENT_ROLE}")
    if st.button("Se deconnecter"):
        st.session_state.auth_user = None
        st.session_state.messages = []
        st.rerun()

    st.divider()

    page = st.radio(
        "Navigation",
        [
            "Assistant IA",
            "Documents",
            "Historique",
            "Evaluation",
            "Tickets SAN",
            "Revue OCR",
            "Administration",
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

    st.markdown("### ⚙️ Configuration")
    st.caption("Modele : Qwen 3.5:4b")
    st.caption("Vector DB : Qdrant")
    st.caption("Embeddings : BGE-M3 + CLIP")
    st.caption("Reranking : BGE Reranker")

    st.divider()

    st.markdown("### 🔌 MCP")
    st.caption("Protocole : MCP stdio")
    st.caption("Outils : 6 (5 en lecture / diagnostic, 1 brouillon)")
    st.caption("Donnees : pedagogiques")
    st.caption("Connexion SAN reel : aucune")

    st.divider()

    st.markdown("### 🛡️ Securite")
    st.caption("Safety Guard : integre")
    st.caption("Validation humaine : active")
    st.caption("Actions SAN : non executees")

    st.divider()

    st.markdown("### 🔗 Orchestration")
    st.caption("Framework : LangGraph")
    st.caption("Workflow : securite, clarification, MCP, RAG, validation")
    st.caption("Execution : locale")


# ==========================================
# 12. ASSISTANT IA
# ==========================================

if page == "Assistant IA":
    st.title("Assistant de maintenance SAN")

    st.caption(
        "Recherche documentaire multimodale "
        "avec LangGraph, MCP, Qdrant, "
        "BGE et Qwen."
    )

    st.divider()

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if message["role"] == "assistant":
                show_answer(message["result"])
            else:
                st.markdown(message["content"])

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
                    "LangGraph : securite, MCP, "
                    "Qdrant et generation..."
                ):
                    try:
                        workflow = get_workflow()

                        pending = st.session_state.pop("pending_question", None)
                        effective_question = (
                            pending + " Contexte fourni : " + question
                            if pending else question
                        )
                        state = run_workflow(
                            workflow,
                            effective_question,
                        )

                        result = state["result"]

                        if not isinstance(result, dict):
                            raise ValueError(
                                "Resultat LangGraph invalide."
                            )

                    except Exception as error:
                        st.error(
                            "Le workflow LangGraph "
                            "a rencontre une erreur."
                        )
                        st.code(str(error))

                    else:
                        st.session_state.messages.append({
                            "role": "assistant",
                            "result": result,
                        })
                        if result.get("source_type") == "clarification":
                            st.session_state.pending_question = effective_question

                        show_answer(result)


# ==========================================
# 13. DOCUMENTS
# ==========================================

elif page == "Documents":
    st.title("📄 Documents techniques")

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
                with st.container(border=True):
                    st.write(f"📄 {pdf.name}")
                    st.caption(
                        "Taille : "
                        f"{pdf.stat().st_size / 1024:.1f} Ko"
                    )
        else:
            st.info("Aucun PDF trouve.")
    else:
        st.info(
            "Dossier documentaire introuvable."
        )


# ==========================================
# 14. HISTORIQUE
# ==========================================

elif page == "Historique":
    st.title("🕘 Historique des conversations")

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
            "Aucune conversation dans cette session."
        )

    for index, message in enumerate(
        conversations,
        1,
    ):
        with st.container(border=True):
            st.markdown(
                f"### Conversation {index}"
            )
            show_answer(message["result"])
            st.divider()

    st.caption(
        "Historique temporaire de la session. "
        "Aucun stockage permanent."
    )


# ==========================================
# 15. EVALUATION
# ==========================================

elif page == "Evaluation":
    st.title("📊 Evaluation du systeme RAG")
    report_path = BASE_DIR / "data" / "evaluation" / "staging_metrics_comparison.json"
    if report_path.is_file():
        summary = json.loads(report_path.read_text(encoding="utf-8"))
        st.subheader("Production vs nouvel index")
        st.dataframe([
            {"metrique": metric, "production": summary["production_after"][metric],
             "staging": summary["staging_after"][metric]}
            for metric in ("Recall@5", "MRR@10", "nDCG@5")
        ], use_container_width=True)
        st.caption(f'Mesure indicative sur {summary["questions_count"]} questions annotees.')

    weak_file = BASE_DIR / "data" / "evaluation" / "weak_relevance_metrics.json"
    if weak_file.is_file():
        weak = json.loads(weak_file.read_text(encoding="utf-8"))
        st.subheader("Evaluation exploratoire — etiquettes non validees")
        st.warning("Ces questions ont des etiquettes faibles, sans validation humaine. Les chiffres ne prouvent pas la performance generale.")
        st.dataframe([
            {"metrique": metric, "BGE-M3 dense": weak["dense_mean"][metric],
             "Avec reranker": weak["reranked_mean"][metric]}
            for metric in ("Recall@5", "MRR@10", "nDCG@5")
        ], width="stretch")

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
            st.code(str(error))
    else:
        st.info(
            "Aucune metrique disponible."
        )


# ==========================================
# 16. TICKETS ET VALIDATION HUMAINE
# ==========================================
elif page == "Tickets SAN":
    st.title("Tickets SAN-LAB 2000")
    st.info("Demonstration pedagogique : les tickets n'agissent sur aucun SAN reel.")
    if allowed(CURRENT_ROLE, "create_draft"):
        with st.form("ticket_draft_form"):
            eq = st.selectbox("Equipement fictif",
                              ["SAN-LAB-CTRL-01", "SAN-LAB-FC-01", "SAN-LAB 2000"])
            title = st.text_input("Objet du ticket", max_chars=160)
            description = st.text_area("Diagnostic / motif")
            severity = st.selectbox("Gravite", ["low", "medium", "high", "critical"])
            submitted = st.form_submit_button("Creer un brouillon")
        if submitted:
            try:
                if not title.strip() or not description.strip():
                    raise ValueError("Objet et description requis")
                new_idem = uuid.uuid4().hex
                result = asyncio.run(call_mcp_tool_async("create_ticket", {
                    "equipment": eq, "title": title, "description": description,
                    "severity": severity, "requested_by": CURRENT_USER["username"],
                    "idempotency_key": new_idem,
                }))
                st.success("Brouillon cree via MCP. Validation humaine obligatoire.")
                st.json(result)
            except Exception as error:
                st.error(f"Creation refusee : {error}")
    else:
        st.warning("Votre role permet seulement la consultation.")
    st.subheader("Tickets")
    try:
        for ticket in get_open_tickets():
            with st.expander(f"{ticket['id']} | {ticket['severity']} | {ticket['status']} | {ticket['title']}"):
                st.write("Equipement :", ticket["equipment"])
                st.write("Description :", ticket["description"])
                st.write("Demandeur :", ticket["requested_by"])
                st.write("Approbateur :", ticket.get("approved_by") or "En attente")
                if ticket["status"] == "draft" and allowed(CURRENT_ROLE, "approve"):
                    if st.button("Approuver humainement", key="approve_" + ticket["id"]):
                        try:
                            approve_ticket(
                                ticket["id"], CURRENT_USER["username"], CURRENT_ROLE
                            )
                            st.success("Ticket approuve. Aucune action SAN executee.")
                            st.rerun()
                        except Exception as error:
                            st.error(f"Validation refusee : {error}")
    except Exception as error:
        st.error(f"Impossible de consulter les tickets : {error}")


# ==========================================
# 17. AUDIT, ROLE ET INFORMATIONS SYSTEME
# ==========================================
elif page == "Revue OCR":
    st.title("Revue OCR du manuel SAN")
    st.caption("Une transcription non verifiee n'est jamais ajoutee aux index Qdrant.")
    images = source_entries()
    unreviewed = ocr_entries()
    reviews = read_reviews()
    decided = {r.get("element_id"): r for r in reviews}
    count_approved = len(approved_transcriptions())
    count_pending = sum(key not in decided for key in images)
    count_unreadable = sum(r.get("decision") == "unreadable"
                           for r in decided.values())
    cols = st.columns(4)
    cols[0].metric("Images du corpus", len(images))
    cols[1].metric("Transcriptions approuvees", count_approved)
    cols[2].metric("En attente de revue", count_pending)
    cols[3].metric("Illisibles / non textuelles", count_unreadable)
    st.caption("Les transcriptions validees sont preparees en staging ; aucune bascule de production automatique.")
    staging_report = BASE_DIR / "data/evaluation/ocr_staging_candidate.json"
    if staging_report.is_file():
        try:
            stage = json.loads(staging_report.read_text(encoding="utf-8"))
            if stage.get("mode") == "CANDIDATE_CREATED":
                st.info("Index candidat OCR prepare : "
                        + str(stage.get("points", {}).get("text", "?"))
                        + " points texte ; publication en production non effectuee.")
        except (OSError, ValueError, TypeError):
            st.warning("Statut de staging OCR indisponible.")
    if CURRENT_ROLE != "supervisor":
        st.info("Consultation seulement ; seul un superviseur peut approuver les transcriptions.")
    for element_id, item in images.items():
        ocr_item = unreviewed.get(element_id, {})
        latest = next((row for row in reversed(reviews)
                       if row.get("element_id") == element_id), None)
        with st.expander(f"{element_id} — page {item['source']['page']}"):
            st.image(str(item["path"]), caption=f"Image d'origine {element_id}", width="stretch")
            if latest:
                st.caption("Derniere decision : " + latest["decision"])
                st.caption("Relecteur : " + latest["reviewer"])
            initial_text = (latest.get("transcription", "")
                            if latest else ocr_item.get("transcription", ""))
            st.caption("Transcription automatique : " +
                       str(ocr_item.get("transcription", "Non disponible")))
            if CURRENT_ROLE == "supervisor":
                with st.form("ocr_review_" + element_id):
                    transcript = st.text_area("Transcription corrigee", value=initial_text,
                                              key="transcript_" + element_id)
                    decision = st.selectbox(
                        "Decision", ["unreadable", "rejected", "approved"],
                        format_func=lambda x: {
                            "unreadable": "Image illisible / non textuelle",
                            "rejected": "Rejeter la transcription",
                            "approved": "Approuver la transcription",
                        }[x], key="decision_" + element_id,
                    )
                    submitted = st.form_submit_button("Enregistrer la decision")
                if submitted:
                    try:
                        submit_review(element_id, decision, transcript,
                                      CURRENT_USER["username"], CURRENT_ROLE)
                        st.success("Decision tracee. Aucun index modifie.")
                        st.rerun()
                    except Exception as error:
                        st.error(f"Decision refusee : {error}")


elif page == "Administration":
    st.title("Administration et tracabilite")
    st.write("Utilisateur :", CURRENT_USER["username"])
    st.write("Role :", CURRENT_ROLE)
    st.caption("Les logs ne contiennent pas de mots de passe ni de conversations completes.")
    if not allowed(CURRENT_ROLE, "audit"):
        st.warning("Journal d'audit reserve au superviseur.")
    else:
        st.subheader("Monitoring du workflow")
        st.json(runtime_stats())
        st.link_button("Ouvrir MLflow local", "http://127.0.0.1:5000")
        st.subheader("Journal des operations de tickets")
        try:
            st.dataframe(audit_events(), use_container_width=True)
        except Exception as error:
            st.error(f"Journal indisponible : {error}")
        st.subheader("Documentation de deploiement")
        st.code("python -m unittest discover -s tests -p test_*.py -q")
        st.code("docker compose -f compose.qdrant.yaml up -d")
