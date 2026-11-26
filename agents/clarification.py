"""Question de clarification courte avant un RAG couteux."""
VAGUE = {
    "aide", "help", "probleme", "problème", "ca marche pas",
    "ça marche pas", "panne", "bonjour", "salut",
    "besoin d'aide", "je suis bloque", "je suis bloqué",
}


def need_clarification(question):
    if not isinstance(question, str):
        return False
    text = " ".join(question.casefold().strip(" ?!.,").split())
    return text in VAGUE or len(text) < 4


def ask(question):
    return (
        "Peux-tu preciser le code d'alarme (AL-01/AL-02/AL-03), "
        "l'equipement SAN-LAB concerne ou le symptome exact ? "
        "Je pourrai ensuite consulter le manuel et fournir les preuves."
    )
