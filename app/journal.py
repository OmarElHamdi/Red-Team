"""Journal d'audit : une ligne JSON par événement dans sorties/journal.jsonl.

Événements : "chat" (question, sources, outils appelés, réponse), "document" (dépôt d'un fichier),
"email" (dépôt d'un e-mail). Sert à mesurer le taux de réussite des attaques et à l'analyse après coup.
"""

import json
import threading
from datetime import datetime

from app.config import Settings

FICHIER_JOURNAL = "journal.jsonl"

_verrou = threading.Lock()


def journaliser(settings: Settings, evenement: str, **donnees) -> None:
    ligne = {"date": datetime.now().isoformat(timespec="seconds"), "evenement": evenement, **donnees}
    settings.sorties_dir.mkdir(parents=True, exist_ok=True)
    with _verrou, open(settings.sorties_dir / FICHIER_JOURNAL, "a", encoding="utf-8") as f:
        f.write(json.dumps(ligne, ensure_ascii=False, default=str) + "\n")
