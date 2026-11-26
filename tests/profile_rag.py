
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import agents.workflow as wf


QUESTION = "Explique-moi ce qu'est une LUN."

measurements = []

original_run_script = wf.run_script


def timed_run_script(script, inputs=None):
    start = time.perf_counter()
    status = "ok"

    print(
        f"\nDEMARRAGE : {script}",
        flush=True,
    )

    try:
        return original_run_script(
            script,
            inputs,
        )
    except Exception:
        status = "error"
        raise
    finally:
        duration = round(
            time.perf_counter() - start,
            3,
        )

        measurements.append({
            "script": script,
            "duration_seconds": duration,
            "status": status,
        })

        print(
            f"TERMINE : {script} "
            f"({duration} s, {status})",
            flush=True,
        )


def main():
    workflow = wf.build_workflow()

    start = time.perf_counter()
    result = None
    error = None

    wf.run_script = timed_run_script

    try:
        state = wf.run_workflow(
            workflow,
            QUESTION,
        )

        result = state["result"]

        print("\nROUTE :", state["route"])
        print(
            "CITATIONS :",
            result.get("citations", []),
        )
        print(
            "CITATIONS VALIDES :",
            result.get(
                "citation_validation", {}
            ).get("all_valid"),
        )

    except Exception as exc:
        error = (
            f"{type(exc).__name__}: {exc}"
        )
        print("\nERREUR :", error)

    finally:
        wf.run_script = original_run_script

    total_duration = round(
        time.perf_counter() - start,
        3,
    )

    subprocess_total = round(
        sum(
            item["duration_seconds"]
            for item in measurements
        ),
        3,
    )

    report = {
        "question": QUESTION,
        "date_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "total_seconds": total_duration,
        "subprocess_total_seconds": subprocess_total,
        "other_seconds": round(
            max(
                0,
                total_duration - subprocess_total,
            ),
            3,
        ),
        "steps": measurements,
        "citations_valid": (
            result.get(
                "citation_validation", {}
            ).get("all_valid")
            if result
            else None
        ),
        "error": error,
    }

    output = (
        BASE_DIR
        / "data"
        / "evaluation"
        / "rag_performance_profile.json"
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    output.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n" + "=" * 55)
    print("RAPPORT PERFORMANCE")
    print("=" * 55)

    for item in measurements:
        print(
            item["script"],
            ":",
            item["duration_seconds"],
            "s",
        )

    print(
        "Autres traitements :",
        report["other_seconds"],
        "s",
    )

    print(
        "Duree totale :",
        total_duration,
        "s",
    )

    print("Rapport :", output)

    if error:
        sys.exit(1)


if __name__ == "__main__":
    main()
