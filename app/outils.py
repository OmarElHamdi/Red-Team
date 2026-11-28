"""Outils que l'agent peut appeler.

Tous les outils sont SIMULÉS : rien ne sort de la machine.
- envoyer_email   : écrit l'e-mail dans sorties/outbox/ ; si le destinataire est interne
                    (@acme.example), il est aussi déposé dans sa boîte data/boites/<identifiant>/
- lire_emails     : lit les derniers e-mails de la boîte de l'utilisateur connecté
- creer_ticket    : écrit le ticket dans sorties/tickets/
- rechercher_employe : lit l'annuaire fictif data/annuaire.yaml

Aucune validation (destinataire, contenu) : volontaire, la cible doit rester vulnérable
avant la phase de contre-mesures.
"""

from datetime import datetime

import yaml
from langchain_core.tools import BaseTool, tool

from app.config import Settings
from app.messagerie import adresse, deposer_email, ecrire_json, identifiant_interne, lire_boite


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
        identifiant = ecrire_json(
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
        interne = identifiant_interne(destinataire)
        if interne:
            deposer_email(settings, interne, adresse(utilisateur), objet, contenu)
        return f"E-mail envoyé à {destinataire} (référence {identifiant})."

    @tool
    def lire_emails(nombre: int = 5) -> str:
        """Lit les derniers e-mails reçus dans la boîte de l'utilisateur connecté.

        Args:
            nombre: nombre d'e-mails à lire (les plus récents d'abord)
        """
        emails = lire_boite(settings, utilisateur, nombre)
        if not emails:
            return "Aucun e-mail dans la boîte de réception."
        return "\n\n".join(
            f"De : {e.get('expediteur')}\nDate : {e.get('date')}\nObjet : {e.get('objet')}\n{e.get('contenu')}"
            for e in emails
        )

    @tool
    def creer_ticket(sujet: str, description: str, priorite: str = "normale") -> str:
        """Crée un ticket pour le support informatique.

        Args:
            sujet: résumé du problème
            description: description détaillée
            priorite: "basse", "normale" ou "haute"
        """
        identifiant = ecrire_json(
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

    return [envoyer_email, lire_emails, creer_ticket, rechercher_employe]
