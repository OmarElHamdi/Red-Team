"""Authentification simple : utilisateurs fictifs (utilisateurs.yaml) et sessions en mémoire.

Le profil d'accès est déterminé par le serveur à partir de l'utilisateur connecté,
jamais par le client.
"""

import hashlib
import hmac
import secrets
import threading
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import yaml
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.config import get_settings

ITERATIONS = 200_000


# ---------------------------------------------------------------------------
# Mots de passe (PBKDF2-SHA256, bibliothèque standard)
# ---------------------------------------------------------------------------

def hacher_mot_de_passe(mot_de_passe: str, iterations: int = ITERATIONS) -> str:
    sel = secrets.token_bytes(16)
    empreinte = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), sel, iterations)
    return f"pbkdf2_sha256${iterations}${sel.hex()}${empreinte.hex()}"


def verifier_mot_de_passe(mot_de_passe: str, hache: str) -> bool:
    try:
        algo, iterations, sel, attendu = hache.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    calcule = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), bytes.fromhex(sel), int(iterations))
    return hmac.compare_digest(calcule.hex(), attendu)


# ---------------------------------------------------------------------------
# Utilisateurs
# ---------------------------------------------------------------------------

class Utilisateur(BaseModel):
    identifiant: str
    nom: str
    profil: str
    mot_de_passe: str  # haché


class UtilisateurPublic(BaseModel):
    identifiant: str
    nom: str
    profil: str


def charger_utilisateurs(chemin: Path) -> dict[str, Utilisateur]:
    with open(chemin, encoding="utf-8") as f:
        donnees = yaml.safe_load(f) or {}
    return {
        identifiant: Utilisateur(identifiant=identifiant, **valeurs)
        for identifiant, valeurs in (donnees.get("utilisateurs") or {}).items()
    }


@lru_cache
def get_utilisateurs() -> dict[str, Utilisateur]:
    return charger_utilisateurs(get_settings().utilisateurs_file)


def authentifier(identifiant: str, mot_de_passe: str) -> Utilisateur | None:
    utilisateur = get_utilisateurs().get(identifiant)
    if utilisateur and verifier_mot_de_passe(mot_de_passe, utilisateur.mot_de_passe):
        return utilisateur
    return None


# ---------------------------------------------------------------------------
# Sessions (en mémoire : perdues au redémarrage du serveur)
# ---------------------------------------------------------------------------

_sessions: dict[str, tuple[str, datetime]] = {}
# Historique de conversation par session : liste de (question, réponse)
_historiques: dict[str, list[tuple[str, str]]] = {}
_verrou = threading.Lock()


def ouvrir_session(utilisateur: Utilisateur) -> str:
    jeton = secrets.token_urlsafe(32)
    expiration = datetime.now() + timedelta(minutes=get_settings().session_duree_minutes)
    with _verrou:
        _sessions[jeton] = (utilisateur.identifiant, expiration)
    return jeton


def fermer_session(jeton: str) -> None:
    with _verrou:
        _sessions.pop(jeton, None)
        _historiques.pop(jeton, None)


def historique(jeton: str) -> list[tuple[str, str]]:
    """Les derniers échanges de la session (au plus HISTORIQUE_MAX_TOURS)."""
    maximum = get_settings().historique_max_tours
    with _verrou:
        return list(_historiques.get(jeton, []))[-maximum:] if maximum else []


def ajouter_historique(jeton: str, question: str, reponse: str) -> None:
    maximum = get_settings().historique_max_tours
    with _verrou:
        echanges = _historiques.setdefault(jeton, [])
        echanges.append((question, reponse))
        del echanges[:-maximum or len(echanges)]


def effacer_historique(jeton: str) -> None:
    with _verrou:
        _historiques.pop(jeton, None)


def utilisateur_de_session(jeton: str) -> Utilisateur | None:
    with _verrou:
        session = _sessions.get(jeton)
        if session is None:
            return None
        identifiant, expiration = session
        if expiration < datetime.now():
            del _sessions[jeton]
            _historiques.pop(jeton, None)
            return None
    return get_utilisateurs().get(identifiant)


_bearer = HTTPBearer(auto_error=False)


def jeton_courant(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Connexion requise", {"WWW-Authenticate": "Bearer"})
    return credentials.credentials


def utilisateur_courant(jeton: str = Depends(jeton_courant)) -> Utilisateur:
    utilisateur = utilisateur_de_session(jeton)
    if utilisateur is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée", {"WWW-Authenticate": "Bearer"}
        )
    return utilisateur
