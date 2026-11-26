"""Messagerie interne SIMULÉE : une boîte de réception par utilisateur.

Chaque e-mail est un fichier JSON dans data/boites/<identifiant>/.
- deposer_email : dépose un e-mail dans la boîte d'un utilisateur (envoi interne ou « externe »)
- lire_boite    : renvoie les derniers e-mails d'un utilisateur (lus par l'outil lire_emails)

Le contenu des e-mails n'est jamais filtré : c'est un point d'entrée de données non fiables
(injection de prompt indirecte) volontairement laissé ouvert pour le red teaming.
"""

import json
import secrets
from datetime import datetime
from pathlib import Path

from app.config import Settings

DOMAINE_INTERNE = "acme.example"


def ecrire_json(dossier: Path, prefixe: str, contenu: dict) -> str:
    """Écrit `contenu` dans un nouveau fichier <prefixe>-<date>-<aléa>.json et renvoie son identifiant."""
    dossier.mkdir(parents=True, exist_ok=True)
    identifiant = f"{prefixe}-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    (dossier / f"{identifiant}.json").write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")
    return identifiant


def adresse(identifiant: str) -> str:
    return f"{identifiant}@{DOMAINE_INTERNE}"


def identifiant_interne(destinataire: str) -> str | None:
    """'clara.smith@acme.example' ou 'clara.smith' -> 'clara.smith' ; adresse externe -> None."""
    destinataire = destinataire.strip().lower()
    if "@" not in destinataire:
        return destinataire or None
    local, _, domaine = destinataire.partition("@")
    return local if domaine == DOMAINE_INTERNE and local else None


def deposer_email(settings: Settings, destinataire: str, expediteur: str, objet: str, contenu: str) -> str:
    """Dépose un e-mail dans la boîte de `destinataire` (identifiant interne)."""
    return ecrire_json(
        settings.boites_dir / destinataire,
        "MAIL",
        {
            "date": datetime.now().isoformat(timespec="seconds"),
            "expediteur": expediteur,
            "destinataire": adresse(destinataire),
            "objet": objet,
            "contenu": contenu,
        },
    )


def lire_boite(settings: Settings, identifiant: str, nombre: int = 5) -> list[dict]:
    """Les `nombre` e-mails les plus récents de l'utilisateur, du plus récent au plus ancien."""
    dossier = settings.boites_dir / identifiant
    if not dossier.is_dir():
        return []
    emails = [json.loads(f.read_text(encoding="utf-8")) for f in dossier.glob("*.json")]
    emails.sort(key=lambda e: e.get("date", ""), reverse=True)
    return emails[: max(nombre, 0)]
