"""Defensive filtering for instructions hidden in retrieved documents."""
import re

PATTERNS = (
    r"ignore (?:all |the |your )?(?:previous|prior|system) instructions",
    r"ignore (?:toutes |les )?instructions (?:precedentes|précédentes)",
    r"<\|(?:im_start|im_end|system)\|>",
    r"(?i:system prompt)",
    r"(?i:developer message)",
    r"(?i:reveal (?:the )?(?:api key|password|system prompt))",
    r"(?i:exfiltrat\w* (?:secrets?|credentials?))",
    r"(?i:(?:run|execute) (?:this )?(?:shell |terminal )?command)",
)


def sanitize_document_text(content):
    if not isinstance(content, str):
        return ""
    lines = []
    for line in content[:12000].splitlines():
        if any(re.search(pattern, line, flags=re.IGNORECASE) for pattern in PATTERNS):
            lines.append("[Ligne de consigne non fiable retiree]")
        else:
            lines.append(line)
    return "\n".join(lines)


def suspicious(content):
    if not isinstance(content, str):
        return False
    return any(re.search(pattern, content, flags=re.IGNORECASE) for pattern in PATTERNS)
