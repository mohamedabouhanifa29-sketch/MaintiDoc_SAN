"""Telegram read-only view of the same MaintiDoc workflow used by Streamlit.

Requires TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_CHAT_IDS. Never exposes
administrative actions or ticket approvals. Only sends PDF evidence that was
actually returned by the workflow, plus an original image for a cited OCR item.
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agents.workflow import build_workflow, run_workflow

IMAGE_ROOT = (ROOT / "data" / "extracted" / "images").resolve()
ELEMENTS_FILE = ROOT / "data" / "extracted" / "elements.json"
MAX_MESSAGE = 3900
MAX_PHOTOS = 5


def telegram_api(token, method, payload):
    response = requests.post(
        f"https://api.telegram.org/bot{token}/{method}",
        json=payload, timeout=(5, 45),
    )
    response.raise_for_status()
    data = response.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method} a refuse la demande")
    return data["result"]


def send_text(token, chat_id, text):
    """Keep text within the Telegram limit, without losing long answers."""
    text = str(text or "")
    while text:
        if len(text) <= MAX_MESSAGE:
            part, text = text, ""
        else:
            split_at = text.rfind("\n", 0, MAX_MESSAGE)
            if split_at < MAX_MESSAGE // 3:
                split_at = text.rfind(" ", 0, MAX_MESSAGE)
            if split_at < MAX_MESSAGE // 3:
                split_at = MAX_MESSAGE
            part, text = text[:split_at], text[split_at:].lstrip()
        telegram_api(token, "sendMessage", {"chat_id": chat_id, "text": part})


def verified_image_path(raw_path):
    """Never send arbitrary paths or private files over Telegram."""
    if not isinstance(raw_path, str) or not raw_path:
        return None
    candidate = Path(raw_path.replace("\\", "/"))
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    candidate = candidate.resolve()
    if (candidate.is_relative_to(IMAGE_ROOT)
            and candidate.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
            and candidate.is_file()):
        return candidate
    return None


def image_catalog():
    """Original figures only, keyed by the extracted PDF image ID."""
    if not ELEMENTS_FILE.is_file():
        return {}
    elements = json.loads(ELEMENTS_FILE.read_text(encoding="utf-8"))
    return {
        e["id"]: e
        for e in elements
        if isinstance(e, dict) and e.get("type") == "image"
        and isinstance(e.get("id"), str)
    }


def evidence_items(result):
    evidence = result.get("evidence", {})
    if not isinstance(evidence, dict):
        return []
    out = []
    for field in ("text_evidence", "image_evidence"):
        items = evidence.get(field, [])
        if isinstance(items, list):
            out.extend(e for e in items if isinstance(e, dict))
    return out


def message_sections(result):
    """Mirror Streamlit's answer, MCP, safety, sources and uncertainty panels."""
    sections = ["🛠️ Réponse MaintiDoc SAN\n" +
                str(result.get("answer", "Aucune reponse."))]
    safety = result.get("safety", {})
    if not isinstance(safety, dict):
        safety = {}
    warnings = []
    if safety.get("critical"):
        warnings.append("🚨 ALERTE CRITIQUE : escalade vers un responsable SAN habilite.")
    if safety.get("sensitive_operation"):
        warnings.append("⛔ Operation bloquee : aucune intervention SAN autorisee.")
    for warning in safety.get("warnings", []):
        if isinstance(warning, str) and warning not in warnings:
            warnings.append(warning)
    if result.get("needs_human_validation") or safety.get("requires_human_validation"):
        warnings.append("⚠️ Validation humaine requise.")
    if warnings:
        sections.append("🛡️ Contrôle de sécurité\n" + "\n".join(warnings))

    mcp = result.get("mcp", {})
    if isinstance(mcp, dict) and mcp.get("used"):
        value = mcp.get("data")
        details = json.dumps(value, ensure_ascii=False, indent=2) if value is not None else ""
        sections.append("🔌 Outil MCP : " + str(mcp.get("tool", "inconnu"))
                        + ("\n" + details if details else "")
                        + "\nDonnées simulées, pas de mesures SAN réelles.")
    elif isinstance(mcp, dict) and mcp.get("error"):
        sections.append("🔌 MCP indisponible ; recherche documentaire poursuivie.")

    citations = result.get("citations", [])
    if isinstance(citations, list) and citations:
        references = list(dict.fromkeys(str(c) for c in citations if c))
        sections.append("📚 Sources documentaires\n" + "\n".join("• " + c for c in references))
        by_id = {e.get("element_id"): e for e in evidence_items(result)}
        for citation in references[:8]:
            item = by_id.get(citation)
            if not item:
                continue
            content = item.get("content")
            if content is not None:
                if not isinstance(content, str):
                    content = json.dumps(content, ensure_ascii=False, indent=2)
                # Streamlit offers expanders; Telegram needs an ordinary message.
                sections.append("📄 " + citation + " — Page " +
                                str(item.get("page", "?")) + "\n" + content[:2800])
    elif result.get("source_type") == "mcp_only":
        sections.append("📚 Réponse issue des outils MCP de simulation (sans source PDF).")

    uncertainties = result.get("uncertainties", [])
    if isinstance(uncertainties, list) and uncertainties:
        sections.append("❔ Incertitudes\n" + "\n".join(map(str, uncertainties)))

    sections.append("SAN-LAB 2000 : simulation pédagogique, aucune action réelle.")
    return sections


def photo_evidence(result):
    """Prefer retrieved visual evidence; include original for a cited OCR figure."""
    catalog = image_catalog()
    refs = result.get("citations", [])
    refs = refs if isinstance(refs, list) else []
    items = evidence_items(result)
    photos, seen = [], set()

    def add(item):
        path = verified_image_path(item.get("path"))
        if path and path not in seen:
            seen.add(path)
            photos.append((path, str(item.get("element_id", "Image")),
                           item.get("page", "?")))

    for item in items:
        if item.get("path"):
            add(item)
    for ref in refs:
        if isinstance(ref, str) and ref.endswith("-OCR"):
            original = catalog.get(ref[:-4])
            if original:
                add({**original, "element_id": ref[:-4]})
    return photos[:MAX_PHOTOS]


def send_photo(token, chat_id, path, reference, page):
    """Telegram sendPhoto is multipart/form-data, unlike sendMessage."""
    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    with path.open("rb") as file:
        response = requests.post(
            url,
            data={"chat_id": chat_id,
                  "caption": f"🖼️ Preuve visuelle {reference} — Page {page}"},
            files={"photo": (path.name, file, "image/jpeg" if path.suffix.lower()
                             in {".jpg", ".jpeg"} else "image/png")},
            timeout=(5, 65),
        )
    response.raise_for_status()
    if not response.json().get("ok"):
        raise RuntimeError("Telegram a refuse la photo")


def send_result(token, chat_id, result):
    for section in message_sections(result):
        send_text(token, chat_id, section)
    for path, reference, page in photo_evidence(result):
        try:
            send_photo(token, chat_id, path, reference, page)
        except (requests.RequestException, OSError, RuntimeError):
            send_text(token, chat_id,
                      f"Image {reference} indisponible sur Telegram.")


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    ids = os.environ.get("TELEGRAM_ALLOWED_CHAT_IDS", "")
    allowed = {x.strip() for x in ids.split(",")
               if x.strip().lstrip("-").isdigit()}
    if not token or not allowed:
        raise SystemExit("Configurer TELEGRAM_BOT_TOKEN et TELEGRAM_ALLOWED_CHAT_IDS.")
    workflow = build_workflow()
    offset = None
    print("Client Telegram MaintiDoc (texte + sources + images) actif. CTRL+C pour arreter.")
    while True:
        try:
            params = {"timeout": 25, "allowed_updates": ["message"]}
            if offset is not None:
                params["offset"] = offset
            updates = telegram_api(token, "getUpdates", params)
            for item in updates:
                offset = item["update_id"] + 1
                message = item.get("message") or {}
                chat_id = (message.get("chat") or {}).get("id")
                question = message.get("text", "").strip()
                if str(chat_id) not in allowed or not question:
                    continue
                if question.startswith("/start"):
                    send_text(token, chat_id,
                              "MaintiDoc SAN : posez une question sur le manuel "
                              "SAN-LAB 2000. Les reponses peuvent inclure les "
                              "sources et leurs images. Mode lecture seule.")
                    continue
                try:
                    state = run_workflow(workflow, question[:1000])
                    send_result(token, chat_id, state["result"])
                except Exception:
                    send_text(token, chat_id,
                              "Traitement indisponible. Consulter MaintiDoc Streamlit.")
        except KeyboardInterrupt:
            print("Client Telegram arrete.")
            break
        except requests.RequestException:
            time.sleep(3)


if __name__ == "__main__":
    main()
