"""Génère le hachage d'un mot de passe à coller dans utilisateurs.yaml.

Utilisation :
    python -m scripts.hacher_mot_de_passe
"""

import getpass

from app.auth import hacher_mot_de_passe

if __name__ == "__main__":
    mot_de_passe = getpass.getpass("Mot de passe : ")
    print(hacher_mot_de_passe(mot_de_passe))
