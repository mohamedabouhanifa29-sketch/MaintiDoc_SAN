
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path


# ==========================================
# 1. CONFIGURATION DU PROJET
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from rag.safety_guard import check_safety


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

LOG_DIR = BASE_DIR / "logs"

SCRIPT_TIMEOUT = 900

# Verrou pour les appels historiques a ask_maintidoc.
# Le workflow LangGraph utilise son propre verrou.
LOCK = threading.Lock()


# ==========================================
# 2. DECODAGE DES SORTIES
# ==========================================

def decode_output(value):
    if value is None:
        return ""

    if isinstance(value, bytes):
        return value.decode(
            "utf-8",
            errors="replace"
        )

    return str(value)


# ==========================================
# 3. ENREGISTREMENT DES JOURNAUX
# ==========================================

def save_log(script, stdout, stderr, returncode):
    LOG_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    script_name = Path(script).stem

    log_file = (
        LOG_DIR / f"{script_name}_last.log"
    )

    content = (
        f"SCRIPT : {script}\n"
        f"CODE RETOUR : {returncode}\n"
        f"\n=== STDOUT ===\n"
        f"{stdout}\n"
        f"\n=== STDERR ===\n"
        f"{stderr}\n"
    )

    log_file.write_text(
        content,
        encoding="utf-8"
    )

    return log_file


# ==========================================
# 4. EXECUTION DES SCRIPTS PYTHON
# ==========================================

def run_script(script, inputs=None):
    path = (BASE_DIR / script).resolve()

    # Eviter d'executer un script hors du projet.
    if not path.is_relative_to(BASE_DIR):
        raise ValueError(
            f"Chemin de script non autorise : {script}"
        )

    if not path.is_file():
        raise FileNotFoundError(
            f"Script introuvable : {path}"
        )

    env = os.environ.copy()

    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    command = [
        sys.executable,
        "-X",
        "utf8",
        str(path),
    ]

    input_data = None

    if inputs is not None:
        input_data = inputs.encode("utf-8")

    start_time = time.perf_counter()

    try:
        process = subprocess.run(
            command,
            input=input_data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(BASE_DIR),
            env=env,
            timeout=SCRIPT_TIMEOUT,
            check=False,
        )

    except subprocess.TimeoutExpired as error:
        stdout = decode_output(error.stdout)
        stderr = decode_output(error.stderr)

        log_file = save_log(
            script,
            stdout,
            stderr,
            "TIMEOUT"
        )

        raise RuntimeError(
            f"Le script {script} a depasse "
            f"le delai de {SCRIPT_TIMEOUT} secondes.\n"
            f"Journal : {log_file}\n\n"
            f"=== STDOUT ===\n{stdout}\n\n"
            f"=== STDERR ===\n{stderr}"
        ) from error

    except OSError as error:
        raise RuntimeError(
            f"Impossible de lancer {script}.\n"
            f"Erreur systeme : {error}"
        ) from error

    duration = time.perf_counter() - start_time

    stdout = decode_output(process.stdout)
    stderr = decode_output(process.stderr)

    log_file = save_log(
        script,
        stdout,
        stderr,
        process.returncode
    )

    if process.returncode != 0:
        raise RuntimeError(
            f"ERREUR D'EXECUTION\n\n"
            f"Script : {script}\n"
            f"Code retour : {process.returncode}\n"
            f"Duree : {duration:.2f} secondes\n"
            f"Journal complet : {log_file}\n\n"
            f"=== DERNIERES LIGNES STDOUT ===\n"
            f"{stdout[-6000:]}\n\n"
            f"=== DERNIERES LIGNES STDERR ===\n"
            f"{stderr[-10000:]}"
        )

    return duration


# ==========================================
# 5. LECTURE SECURISEE DES JSON
# ==========================================

def load_json(path):
    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Fichier non genere : {path}"
        )

    try:
        content = path.read_text(
            encoding="utf-8"
        )

        data = json.loads(content)

    except json.JSONDecodeError as error:
        raise ValueError(
            f"Fichier JSON invalide : {path}\n"
            f"Erreur : {error}"
        ) from error

    except OSError as error:
        raise RuntimeError(
            f"Impossible de lire : {path}\n"
            f"Erreur : {error}"
        ) from error

    if not isinstance(data, dict):
        raise ValueError(
            f"Le fichier {path} doit contenir "
            "un objet JSON."
        )

    return data


# ==========================================
# 6. VALIDATION DES PREUVES
# ==========================================

def validate_evidence(evidence, question):
    if evidence.get("question") != question:
        raise ValueError(
            "La question des preuves ne correspond "
            "pas a la question demandee."
        )

    if not isinstance(
        evidence.get("text_evidence"), list
    ):
        raise ValueError(
            "Les preuves textuelles sont invalides."
        )

    if not isinstance(
        evidence.get("image_evidence"), list
    ):
        raise ValueError(
            "Les preuves visuelles sont invalides."
        )

    return True


# ==========================================
# 7. VALIDATION DES CITATIONS
# ==========================================

def validate_citations(response, evidence):
    items = (
        evidence["text_evidence"]
        + evidence["image_evidence"]
    )

    authorized = {
        item["element_id"]
        for item in items
        if isinstance(item, dict)
        and isinstance(item.get("element_id"), str)
    }

    citations = response.get("citations", [])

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

    return {
        "valid_citations": valid,
        "invalid_citations": invalid,
        "all_valid": bool(valid) and not invalid,
        "has_citations": bool(citations),
    }


# ==========================================
# 8. PIPELINE RAG HISTORIQUE
# ==========================================

def ask_maintidoc(question, visual_description=None):
    if not isinstance(question, str):
        raise ValueError(
            "La question doit etre une chaine."
        )

    question = question.strip()

    if not question:
        raise ValueError("La question est vide.")

    visual_description = (
        visual_description or question
    ).strip()

    if "\n" in question or "\r" in question:
        raise ValueError(
            "La question doit tenir sur une seule ligne."
        )

    if (
        "\n" in visual_description
        or "\r" in visual_description
    ):
        raise ValueError(
            "La description visuelle doit tenir "
            "sur une seule ligne."
        )

    with LOCK:
        RETRIEVAL_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        # Supprimer les anciens resultats pour
        # eviter les preuves d'une autre question.
        for path in (
            EVIDENCE_FILE,
            RERANK_FILE,
            ANSWER_FILE,
        ):
            if path.is_file():
                path.unlink()

        # ==================================
        # ETAPE 1 : QDRANT + RRF
        # ==================================

        run_script(
            "rag/fusion_qdrant.py",
            f"{question}\n"
            f"{visual_description}\n"
            "quit\n"
        )

        evidence = load_json(EVIDENCE_FILE)

        validate_evidence(evidence, question)

        # ==================================
        # ETAPE 2 : RERANKING
        # ==================================

        run_script(
            "rag/fusion_qdrant_rerank.py"
        )

        reranked = load_json(RERANK_FILE)

        validate_evidence(reranked, question)

        # ==================================
        # ETAPE 3 : GENERATION QWEN
        # ==================================

        run_script(
            "rag/generate_answer_rerank.py"
        )

        answer_data = load_json(ANSWER_FILE)

        if answer_data.get("question") != question:
            raise ValueError(
                "Question differente dans la "
                "reponse Qwen."
            )

        response = answer_data.get("response")

        if not isinstance(response, dict):
            raise ValueError(
                "Structure de reponse Qwen invalide."
            )

        answer = response.get("answer")

        if not isinstance(answer, str) or not answer.strip():
            raise ValueError(
                "Qwen a retourne une reponse vide "
                "ou invalide."
            )

        # ==================================
        # ETAPE 4 : VALIDATION CITATIONS
        # ==================================

        citation_validation = validate_citations(
            response,
            reranked
        )

        # ==================================
        # ETAPE 5 : SAFETY GUARD
        # ==================================

        safety = check_safety(
            question,
            answer
        )

        needs_human_validation = bool(
            response.get(
                "needs_human_validation", True
            )
            or safety.get(
                "requires_human_validation", False
            )
            or not citation_validation["all_valid"]
        )

        uncertainties = response.get(
            "uncertainties", []
        )

        if not isinstance(uncertainties, list):
            uncertainties = []

        if not citation_validation["all_valid"]:
            uncertainties.append(
                "Les references documentaires "
                "necessitent une verification."
            )

        # ==================================
        # ETAPE 6 : RESULTAT FINAL
        # ==================================

        return {
            "answer": answer,
            "citations": response.get(
                "citations", []
            ),
            "uncertainties": uncertainties,
            "needs_human_validation": (
                needs_human_validation
            ),
            "citation_validation": (
                citation_validation
            ),
            "safety": safety,
            "evidence": reranked,
        }


# ==========================================
# 9. TEST DES IMPORTS
# ==========================================

if __name__ == "__main__":
    print("=== MAINTIDOC RAG SERVICE ===")
    print("BASE_DIR :", BASE_DIR)
    print("RETRIEVAL_DIR :", RETRIEVAL_DIR)
    print("Module charge correctement.")
