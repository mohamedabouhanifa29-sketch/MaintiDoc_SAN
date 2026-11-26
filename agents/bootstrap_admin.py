"""Initialise un superviseur local avec un secret aleatoire a usage initial."""
import secrets
from pathlib import Path

from auth_local import add_user, user_count

ROOT = Path(__file__).resolve().parent.parent
CREDENTIALS = ROOT / "data" / "private" / "first_login.txt"


def main():
    if user_count():
        print("Comptes deja presents. Ne pas regenerer de mot de passe.")
        return
    password = secrets.token_urlsafe(24)
    add_user("admin", password, "supervisor")
    CREDENTIALS.parent.mkdir(parents=True, exist_ok=True)
    CREDENTIALS.write_text(
        "Utilisateur: admin\nMot de passe initial: " + password
        + "\nSupprimer ce fichier apres la premiere connexion.\n",
        encoding="utf-8")
    print("Compte superviseur 'admin' cree.")
    print("Identifiants initiaux dans :", CREDENTIALS)
    print("Ne pas diffuser ce fichier.")


if __name__ == "__main__":
    main()
