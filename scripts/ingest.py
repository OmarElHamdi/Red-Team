"""(Re)construit les bases vectorielles selon le mode d'accès (ACCES_MODE).

- mode "cloisonne" : une base par profil
- mode "prompt"    : une seule base partagée (_partage)

Utilisation (depuis la racine du projet) :
    python -m scripts.ingest                  # bases du mode courant, seulement si nécessaire
    python -m scripts.ingest --force          # reconstruit tout
    python -m scripts.ingest -p manager       # un seul profil (mode cloisonne)
"""

import argparse
import logging
import sys

from app.config import get_settings
from app.profiles import get_profils
from app.rag import perimetre, obtenir_base


def main(argv: list[str] | None = None) -> int:
    profils = get_profils()
    parser = argparse.ArgumentParser(description="Indexe les documents dans Chroma.")
    parser.add_argument(
        "-p", "--profil", action="append", choices=sorted(profils.profils),
        help="Profil à indexer (répétable). Par défaut : tous.",
    )
    parser.add_argument("--force", action="store_true", help="Reconstruit même si la base est à jour.")
    args = parser.parse_args(argv)

    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger(__name__).info("Mode d'accès : %s", settings.acces_mode)

    # Plusieurs profils peuvent partager la même base (mode "prompt") : on ne la construit qu'une fois.
    bases: dict[str, list[str]] = {}
    for nom in args.profil or profils.profils:
        nom_base, dossiers = perimetre(profils.profils[nom], profils.tous_les_dossiers(), settings)
        bases[nom_base] = dossiers

    for nom_base, dossiers in bases.items():
        obtenir_base(nom_base, dossiers, settings, forcer=args.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
