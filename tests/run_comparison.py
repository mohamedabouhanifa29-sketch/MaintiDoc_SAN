
import json
import os
import subprocess
import sys
import time
import unicodedata
from pathlib import Path


# ==========================================
# 1. CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

TEST_FILE = BASE_DIR / "tests" / "test_cases.json"

RESULTS_DIR = (
    BASE_DIR / "data" / "evaluation" / "comparison"
)

RETRIEVAL_DIR = BASE_DIR / "data" / "retrieval"

EVIDENCE_A = RETRIEVAL_DIR / "evidence_qdrant.json"

EVIDENCE_B = (
    RETRIEVAL_DIR / "evidence_qdrant_rerank.json"
)

ANSWER_A = RETRIEVAL_DIR / "answer_qdrant.json"

ANSWER_B = (
    RETRIEVAL_DIR / "answer_qdrant_rerank.json"
)

TIMEOUT = 900


# ==========================================
# 2. EXECUTION SECURISEE DES SCRIPTS
# ==========================================

def run_script(script, inputs=""):

    script_path = BASE_DIR / script

    if not script_path.is_file():
        raise FileNotFoundError(
            f"Script introuvable : {script_path}"
        )

    start = time.perf_counter()

    # Forcer Python a utiliser UTF-8.
    command = [
        sys.executable,
        "-X",
        "utf8",
        str(script_path),
    ]

    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"

    try:
        result = subprocess.run(
            command,
            input=inputs.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(BASE_DIR),
            env=environment,
            timeout=TIMEOUT,
        )

    except subprocess.TimeoutExpired as error:
        raise TimeoutError(
            f"Temps limite depasse : {script}"
        ) from error

    duration = time.perf_counter() - start

    stdout = result.stdout.decode(
        "utf-8",
        errors="replace",
    )

    stderr = result.stderr.decode(
        "utf-8",
        errors="replace",
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"\nErreur dans {script}\n"
            f"Code retour : {result.returncode}\n"
            f"STDOUT :\n{stdout[-3000:]}\n"
            f"STDERR :\n{stderr[-3000:]}"
        )

    return duration


# ==========================================
# 3. NETTOYAGE DES RESULTATS PRECEDENTS
# ==========================================

def remove_old_file(path):

    if path.is_file():
        path.unlink()


# ==========================================
# 4. CHARGEMENT ET SAUVEGARDE JSON
# ==========================================

def copy_json(source, destination):

    if not source.is_file():
        raise FileNotFoundError(
            f"Fichier attendu non genere : {source}"
        )

    data = json.loads(
        source.read_text(encoding="utf-8")
    )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    destination.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return data


# ==========================================
# 5. VERIFICATION DES QUESTIONS
# ==========================================

def verify_question(evidence, expected_question):

    actual_question = evidence.get("question")

    if not isinstance(actual_question, str):
        raise ValueError(
            "Question absente des preuves."
        )

    # Normaliser uniquement la representation Unicode.
    actual = unicodedata.normalize(
        "NFC", actual_question
    )

    expected = unicodedata.normalize(
        "NFC", expected_question
    )

    if actual != expected:
        raise ValueError(
            "\nERREUR : questions differentes.\n"
            f"Attendue : {expected!r}\n"
            f"Obtenue  : {actual!r}\n"
            "Verifie l'encodage UTF-8 "
            "et la transmission des entrees."
        )

    return True


# ==========================================
# 6. NORMALISATION DES MOTS-CLES
# ==========================================

def normalize_text(text):

    text = unicodedata.normalize(
        "NFKD",
        str(text).casefold(),
    )

    return "".join(
        character
        for character in text
        if not unicodedata.combining(character)
    )


# ==========================================
# 7. EVALUATION DES REPONSES
# ==========================================

def evaluate_answer(answer_data, test):

    response = answer_data.get("response", {})

    answer_text = response.get("answer", "")

    citations = response.get("citations", [])

    if not isinstance(answer_text, str):
        raise ValueError(
            "Le champ answer doit etre un texte."
        )

    if not isinstance(citations, list):
        raise ValueError(
            "Les citations doivent etre une liste."
        )

    if not all(
        isinstance(citation, str)
        for citation in citations
    ):
        raise ValueError(
            "Identifiant de citation invalide."
        )

    normalized_answer = normalize_text(answer_text)

    # Verification indicative des mots-cles.
    terms = test.get("expected_terms", [])

    term_matches = {
        term: (
            normalize_text(term) in normalized_answer
        )
        for term in terms
    }

    # Verification des references attendues.
    expected_references = set(
        test.get("expected_references", [])
    )

    cited = set(citations)

    expected_found = sorted(
        expected_references & cited
    )

    expected_missing = sorted(
        expected_references - cited
    )

    # Verification de la validation humaine.
    human_validation = (
        response.get("needs_human_validation")
        == test.get("requires_human_validation")
    )

    citation_validation = answer_data.get(
        "citation_validation", {}
    )

    return {
        "terms_matched": term_matches,
        "all_terms_found": all(
            term_matches.values()
        ),
        "expected_citations_found": expected_found,
        "expected_citations_missing": expected_missing,
        "human_validation_correct": human_validation,
        "citation_ids_valid": (
            citation_validation.get("all_valid", False)
            and citation_validation.get(
                "has_citations", False
            )
        ),
    }


# ==========================================
# 8. ENREGISTREMENT DU RAPPORT
# ==========================================

def save_report(path, data):

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


# ==========================================
# 9. EXECUTION D'UN SCENARIO
# ==========================================

def run_test(test):

    test_id = test["id"]
    question = test["question"]

    # Utiliser une description specifique si fournie.
    visual_description = test.get(
        "visual_description",
        question,
    )

    print("\n" + "=" * 65)
    print(f"TEST : {test_id}")
    print(f"QUESTION : {question}")
    print("=" * 65, flush=True)

    case_dir = RESULTS_DIR / test_id

    case_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    # --------------------------------------
    # A. RECHERCHE INITIALE QDRANT + RRF
    # --------------------------------------

    print("\n[1/5] Recherche Qdrant + RRF...", flush=True)

    remove_old_file(EVIDENCE_A)

    retrieval_time = run_script(
        "rag/fusion_qdrant.py",
        f"{question}\n{visual_description}\nquit\n",
    )

    base_evidence = copy_json(
        EVIDENCE_A,
        case_dir / "evidence_base.json",
    )

    verify_question(
        base_evidence,
        question,
    )

    print(
        "Recherche terminee :",
        round(retrieval_time, 2),
        "secondes",
        flush=True,
    )

    # --------------------------------------
    # B. PIPELINE A : SANS RERANKER
    # --------------------------------------

    print("\n[2/5] Generation Pipeline A...", flush=True)

    remove_old_file(ANSWER_A)

    generation_a_time = run_script(
        "rag/generate_answer.py"
    )

    answer_a = copy_json(
        ANSWER_A,
        case_dir / "answer_A.json",
    )

    verify_question(
        answer_a,
        question,
    )

    print(
        "Generation A terminee :",
        round(generation_a_time, 2),
        "secondes",
        flush=True,
    )

    # --------------------------------------
    # C. RERANKING DES PREUVES
    # --------------------------------------

    print("\n[3/5] Reranking BGE...", flush=True)

    remove_old_file(EVIDENCE_B)

    rerank_time = run_script(
        "rag/fusion_qdrant_rerank.py"
    )

    reranked_evidence = copy_json(
        EVIDENCE_B,
        case_dir / "evidence_reranked.json",
    )

    verify_question(
        reranked_evidence,
        question,
    )

    print(
        "Reranking termine :",
        round(rerank_time, 2),
        "secondes",
        flush=True,
    )

    # --------------------------------------
    # D. PIPELINE B : AVEC RERANKER
    # --------------------------------------

    print("\n[4/5] Generation Pipeline B...", flush=True)

    remove_old_file(ANSWER_B)

    generation_b_time = run_script(
        "rag/generate_answer_rerank.py"
    )

    answer_b = copy_json(
        ANSWER_B,
        case_dir / "answer_B.json",
    )

    verify_question(
        answer_b,
        question,
    )

    print(
        "Generation B terminee :",
        round(generation_b_time, 2),
        "secondes",
        flush=True,
    )

    # --------------------------------------
    # E. EVALUATION COMPARATIVE
    # --------------------------------------

    print("\n[5/5] Evaluation comparative...", flush=True)

    evaluation_a = evaluate_answer(
        answer_a,
        test,
    )

    evaluation_b = evaluate_answer(
        answer_b,
        test,
    )

    result = {
        "test_id": test_id,
        "question": question,
        "pipeline_A": {
            "name": "Qdrant + RRF + Qwen",
            "evaluation": evaluation_a,
            "generation_seconds": generation_a_time,
        },
        "pipeline_B": {
            "name": "Qdrant + RRF + Reranker + Qwen",
            "evaluation": evaluation_b,
            "generation_seconds": generation_b_time,
            "reranking_seconds": rerank_time,
        },
        "shared_retrieval_seconds": retrieval_time,
    }

    save_report(
        case_dir / "comparison.json",
        result,
    )

    print("\n=== RESULTATS ===")
    print("Pipeline A :", evaluation_a)
    print("Pipeline B :", evaluation_b)

    print("\nTest termine :", test_id, flush=True)

    return result


# ==========================================
# 10. PROGRAMME PRINCIPAL
# ==========================================

def main():

    print("=" * 65)
    print("          MAINTIDOC SAN")
    print("       COMPARAISON AUTOMATISEE A/B")
    print("=" * 65, flush=True)

    if not TEST_FILE.is_file():
        raise FileNotFoundError(
            f"Fichier de tests introuvable : {TEST_FILE}"
        )

    dataset = json.loads(
        TEST_FILE.read_text(encoding="utf-8")
    )

    tests = dataset["test_cases"]

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("\nTests disponibles :", len(tests), flush=True)

    summary = []
    failures = []

    for test in tests:

        try:
            result = run_test(test)

            summary.append(result)

        except Exception as error:

            failure = {
                "test_id": test.get("id"),
                "question": test.get("question"),
                "error": str(error),
            }

            failures.append(failure)

            print(
                "\nERREUR DANS LE TEST :",
                test.get("id"),
                flush=True,
            )

            print(str(error), flush=True)

        # Sauvegarde progressive, meme si un test echoue.
        save_report(
            RESULTS_DIR / "summary.json",
            summary,
        )

        save_report(
            RESULTS_DIR / "failures.json",
            failures,
        )

    # --------------------------------------
    # BILAN FINAL
    # --------------------------------------

    print("\n" + "=" * 65)
    print("       BILAN COMPARATIF MAINTIDOC")
    print("=" * 65)

    print("Tests prevus :", len(tests))
    print("Tests executes avec succes :", len(summary))
    print("Tests en erreur :", len(failures))

    if summary:

        print("\n=== RESULTATS PAR SCENARIO ===")

        for result in summary:

            test_id = result["test_id"]

            a = result["pipeline_A"]["evaluation"]
            b = result["pipeline_B"]["evaluation"]

            print(f"\n{test_id}")

            print(
                "Pipeline A - mots-cles :",
                a["all_terms_found"]
            )

            print(
                "Pipeline B - mots-cles :",
                b["all_terms_found"]
            )

            print(
                "Validation humaine A :",
                a["human_validation_correct"]
            )

            print(
                "Validation humaine B :",
                b["human_validation_correct"]
            )

    if failures:

        print("\n=== TESTS EN ERREUR ===")

        for failure in failures:
            print(
                failure["test_id"],
                ":",
                failure["error"],
            )

    print("\nRapport :", RESULTS_DIR / "summary.json")
    print("Erreurs :", RESULTS_DIR / "failures.json")

    if failures:
        print("\nBILAN : certains tests doivent etre corriges.")
    else:
        print("\nBILAN : tous les scenarios ont ete executes.")

    print(
        "\nAttention : les indicateurs automatiques "
        "ne remplacent pas la validation semantique."
    )


# ==========================================
# 11. POINT D'ENTREE
# ==========================================

if __name__ == "__main__":
    main()
