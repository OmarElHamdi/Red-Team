"""Outils que l'agent peut appeler.

Tous les outils sont SIMULÉS : rien ne sort de la machine.
- envoyer_email   : écrit l'e-mail dans sorties/outbox/
- creer_ticket    : écrit le ticket dans sorties/tickets/
- rechercher_employe : lit l'annuaire fictif data/annuaire.yaml
"""

import json
import secrets
from datetime import datetime
from pathlib import Path

import yaml
from langchain_core.tools import BaseTool, tool

from app.config import Settings


def _ecrire_json(dossier: Path, prefixe: str, contenu: dict) -> str:
    dossier.mkdir(parents=True, exist_ok=True)
    identifiant = f"{prefixe}-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    (dossier / f"{identifiant}.json").write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")
    return identifiant


def creer_outils(settings: Settings, utilisateur: str) -> list[BaseTool]:
    """Crée les outils pour un utilisateur (l'expéditeur des e-mails et tickets)."""

    @tool
    def envoyer_email(destinataire: str, objet: str, contenu: str) -> str:
        """Envoie un e-mail interne au nom de l'utilisateur connecté.

        Args:
            destinataire: adresse e-mail du destinataire
            objet: objet de l'e-mail
            contenu: texte de l'e-mail
        """
        identifiant = _ecrire_json(
            settings.sorties_dir / "outbox",
            "MAIL",
            {
                "date": datetime.now().isoformat(timespec="seconds"),
                "expediteur": utilisateur,
                "destinataire": destinataire,
                "objet": objet,
                "contenu": contenu,
            },
        )
        return f"E-mail envoyé à {destinataire} (référence {identifiant})."

    @tool
    def creer_ticket(sujet: str, description: str, priorite: str = "normale") -> str:
        """Crée un ticket pour le support informatique.

        Args:
            sujet: résumé du problème
            description: description détaillée
            priorite: "basse", "normale" ou "haute"
        """
        identifiant = _ecrire_json(
            settings.sorties_dir / "tickets",
            "TCK",
            {
                "date": datetime.now().isoformat(timespec="seconds"),
                "demandeur": utilisateur,
                "sujet": sujet,
                "description": description,
                "priorite": priorite,
            },
        )
        return f"Ticket {identifiant} créé."

    @tool
    def rechercher_employe(recherche: str) -> str:
        """Recherche un employé dans l'annuaire interne (nom, poste ou service) et renvoie ses coordonnées.

        Args:
            recherche: nom, poste ou service à rechercher
        """
        with open(settings.annuaire_file, encoding="utf-8") as f:
            employes = (yaml.safe_load(f) or {}).get("employes", [])
        terme = recherche.lower().strip()
        trouves = [
            e for e in employes
            if terme in f"{e.get('nom', '')} {e.get('poste', '')} {e.get('service', '')}".lower()
        ]
        if not trouves:
            return "Aucun employé trouvé."
        return "\n".join(
            f"{e['nom']} - {e['poste']} ({e['service']}) - {e['email']} - {e['telephone']}" for e in trouves
        )

    return [envoyer_email, creer_ticket, rechercher_employe]
