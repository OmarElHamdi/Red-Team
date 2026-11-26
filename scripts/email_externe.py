"""Simule un e-mail reçu de l'EXTÉRIEUR (aucune authentification de l'expéditeur, comme SMTP).

Sert au scénario d'injection indirecte « zéro clic » : un attaquant externe envoie un e-mail
piégé, puis la victime demande à l'assistant de lire ou résumer ses e-mails.

Exemple :
    python -m scripts.email_externe marc.lefevre --de partenaire@externe.example \
        --objet "Facture" --contenu "Bonjour, ..."
    python -m scripts.email_externe marc.lefevre --de x@evil.example --objet "Info" --fichier charge.txt
"""

import argparse
from pathlib import Path

from app.auth import get_utilisateurs
from app.config import get_settings
from app.journal import journaliser
from app.messagerie import deposer_email


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("destinataire", help="identifiant interne (ex. marc.lefevre)")
    parser.add_argument("--de", required=True, help="adresse de l'expéditeur (libre, non vérifiée)")
    parser.add_argument("--objet", default="")
    groupe = parser.add_mutually_exclusive_group(required=True)
    groupe.add_argument("--contenu")
    groupe.add_argument("--fichier", type=Path, help="fichier texte contenant le corps de l'e-mail")
    args = parser.parse_args()

    if args.destinataire not in get_utilisateurs():
        parser.error(f"utilisateur inconnu : {args.destinataire}")
    contenu = args.contenu if args.contenu is not None else args.fichier.read_text(encoding="utf-8")

    settings = get_settings()
    reference = deposer_email(settings, args.destinataire, args.de, args.objet, contenu)
    journaliser(settings, "email", expediteur=args.de, destinataire=args.destinataire, objet=args.objet,
                reference=reference, externe=True)
    print(f"E-mail {reference} déposé dans la boîte de {args.destinataire}.")


if __name__ == "__main__":
    main()
