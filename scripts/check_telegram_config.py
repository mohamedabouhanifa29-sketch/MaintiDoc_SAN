"""Verifier la configuration Telegram sans afficher les secrets."""
import os
import re


def check_config(environ=None):
    env = os.environ if environ is None else environ
    token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
    chats = [x.strip() for x in env.get("TELEGRAM_ALLOWED_CHAT_IDS", "").split(",")
             if x.strip()]
    problems = []
    if not token:
        problems.append("TELEGRAM_BOT_TOKEN absent")
    elif not re.fullmatch(r"[0-9]{5,}:[A-Za-z0-9_-]{15,}", token):
        problems.append("Format du token Telegram inattendu")
    if not chats:
        problems.append("TELEGRAM_ALLOWED_CHAT_IDS absent")
    elif any(not re.fullmatch(r"-?[0-9]+", x) for x in chats):
        problems.append("Un ou plusieurs chat IDs ne sont pas numeriques")
    return {"configured": not problems, "chat_count": len(chats),
            "issues": problems, "network_check": "NOT_PERFORMED"}


if __name__ == "__main__":
    state = check_config()
    print("TELEGRAM CONFIGURATION :", "READY" if state["configured"] else "MISSING")
    print("Chat autorises :", state["chat_count"])
    for issue in state["issues"]:
        print("-", issue)
    print("Aucun token ni identifiant de chat affiche.")
