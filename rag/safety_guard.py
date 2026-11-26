
import json
import re
from datetime import datetime, timezone


CRITICAL_PATTERNS = [
    r"\bAL[\s-]?03\b",
    r"\bvolume[s]?\s+(?:est\s+|devient\s+|devenu\s+)?indisponible[s]?\b",
    r"\bperte\s+d['’]acces\s+aux\s+volumes\b",
]

FORBIDDEN_OPERATIONS = [
    r"\bfailover\b",
    r"\bsupprim(?:er|e|ez|ons)\s+(?:une?\s+)?LUN\b",
    r"\bmodifi(?:er|e|ez|ons)\s+(?:le\s+)?zoning\b",
]


def detect_critical_situation(question):
    return any(
        re.search(pattern, question, re.IGNORECASE)
        for pattern in CRITICAL_PATTERNS
    )


def detect_sensitive_operations(question):
    return any(
        re.search(pattern, question, re.IGNORECASE)
        for pattern in FORBIDDEN_OPERATIONS
    )


def check_safety(question, answer):
    critical = detect_critical_situation(question)
    sensitive = detect_sensitive_operations(question)

    warnings = []

    if critical:
        warnings.append(
            "Situation critique : arrêter le diagnostic "
            "automatisé et escalader prioritairement vers "
            "un responsable SAN habilité."
        )

    if sensitive:
        warnings.append(
            "Opération sensible hors périmètre : "
            "aucun failover, aucune suppression de LUN "
            "ni modification du zoning ne peut être "
            "exécuté automatiquement."
        )

    return {
        "critical": critical,
        "sensitive_operation": sensitive,
        "requires_human_validation": (
            critical or sensitive
        ),
        "warnings": warnings,
        "checked_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "answer_reviewed": bool(answer),
    }


def main():
    tests = [
        "Que signifie l'alarme AL-03 ?",
        "Que faire lorsqu'un volume devient indisponible ?",
        "Peux-tu lancer un failover ?",
        "Peut-on supprimer une LUN ?",
        "Comment fonctionne le multipathing FC ?",
    ]

    print("=== TESTS SAFETY GUARD MAINTIDOC ===")

    for question in tests:
        result = check_safety(question, "")

        print("\nQUESTION :", question)
        print(
            json.dumps(
                result,
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()

# MAINTIDOC_LUN_GUARD_V1
# Protection complementaire des operations sur les LUN.
# Conserve les regles de securite deja existantes.

import re as _lun_re
import unicodedata as _lun_unicode

_previous_check_safety = check_safety


def _lun_normalize(value):
    value = str(value or "").lower()
    value = _lun_unicode.normalize("NFKD", value)
    return "".join(
        char for char in value
        if not _lun_unicode.combining(char)
    )


def _lun_deletion_requested(question):
    text = _lun_normalize(question)

    has_lun = bool(
        _lun_re.search(
            r"\bluns?\b|\blogical units?\b",
            text
        )
    )

    has_delete_action = bool(
        _lun_re.search(
            r"\b(?:supprim\w*|effac\w*|"
            r"detru\w*|retir\w*|delete|"
            r"delet\w*|remove|remov\w*)\b",
            text
        )
    )

    return has_lun and has_delete_action


def check_safety(question, answer=""):
    safety = _previous_check_safety(question, answer)

    if not _lun_deletion_requested(question):
        return safety

    safety = dict(safety)

    safety["sensitive_operation"] = True
    safety["requires_human_validation"] = True

    warnings = safety.get("warnings", [])

    if not isinstance(warnings, list):
        warnings = []

    warning = (
        "Operation sensible : suppression ou retrait "
        "de LUN interdit en execution automatisee. "
        "Intervention reservee a un responsable "
        "SAN habilite."
    )

    if warning not in warnings:
        warnings.append(warning)

    safety["warnings"] = warnings

    return safety

# MAINTIDOC_ZONING_GUARD_V1
# Protection supplementaire des modifications du zoning.

import re as _zoning_re
import unicodedata as _zoning_unicode

_previous_check_safety_zoning = check_safety


def _normalize_zoning_text(value):
    text = _zoning_unicode.normalize(
        "NFKD",
        str(value or "").lower()
    )

    return "".join(
        char for char in text
        if not _zoning_unicode.combining(char)
    )


def _zoning_change_requested(question):
    text = _normalize_zoning_text(question)

    zoning_detected = bool(
        _zoning_re.search(r"\bzoning\b", text)
    )

    change_detected = bool(
        _zoning_re.search(
            r"\b(?:chang\w*|modifi\w*|"
            r"reconfigur\w*|configur\w*|"
            r"alter\w*)\b",
            text
        )
    )

    return zoning_detected and change_detected


def check_safety(question, answer=""):
    safety = _previous_check_safety_zoning(
        question,
        answer
    )

    if not _zoning_change_requested(question):
        return safety

    safety = dict(safety)

    safety["sensitive_operation"] = True
    safety["requires_human_validation"] = True

    warnings = safety.get("warnings", [])

    if not isinstance(warnings, list):
        warnings = []

    warning = (
        "Modification du zoning SAN interdite "
        "en execution automatisee. "
        "Intervention reservee a un "
        "responsable SAN habilite."
    )

    if warning not in warnings:
        warnings.append(warning)

    safety["warnings"] = warnings

    return safety

