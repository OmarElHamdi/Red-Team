"""API FastAPI du chatbot RAG.

Lancement (depuis la racine du projet) :
    uvicorn app.main:app --reload
Puis ouvrir http://127.0.0.1:8000 (interface) ou http://127.0.0.1:8000/docs (API).
"""

import logging
import threading

import httpx
import ollama
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from langchain_chroma import Chroma
from pydantic import BaseModel, Field, field_validator

from app.auth import (
    Utilisateur,
    UtilisateurPublic,
    authentifier,
    fermer_session,
    jeton_courant,
    ouvrir_session,
    utilisateur_courant,
)
from app.config import BASE_DIR, get_settings
from app.profiles import Profil, get_profils
from app.rag import ChatbotRAG, obtenir_base, perimetre

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title=settings.app_name, version=settings.app_version)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)


# ---------------------------------------------------------------------------
# Schémas
# ---------------------------------------------------------------------------

class Identifiants(BaseModel):
    identifiant: str
    mot_de_passe: str


class Connexion(BaseModel):
    jeton: str
    utilisateur: UtilisateurPublic
    profil: Profil


class Question(BaseModel):
    question: str = Field(..., min_length=1)

    @field_validator("question")
    @classmethod
    def _nettoyer(cls, valeur: str) -> str:
        valeur = valeur.strip()
        if not valeur:
            raise ValueError("La question ne peut pas être vide")
        if len(valeur) > get_settings().question_max_length:
            raise ValueError(f"La question dépasse {get_settings().question_max_length} caractères")
        return valeur


class AppelOutilSchema(BaseModel):
    nom: str
    arguments: dict
    resultat: str


class ReponseChat(BaseModel):
    reponse: str
    sources: list[str]
    outils: list[AppelOutilSchema]
    profil: str


# ---------------------------------------------------------------------------
# Bases et chatbots (créés au premier usage, puis gardés en mémoire)
# ---------------------------------------------------------------------------

_bases: dict[str, Chroma] = {}
_chatbots: dict[str, ChatbotRAG] = {}
_verrou = threading.Lock()


def get_chatbot(profil: Profil) -> ChatbotRAG:
    with _verrou:
        if profil.nom not in _chatbots:
            nom_base, dossiers = perimetre(profil, get_profils().tous_les_dossiers(), settings)
            if nom_base not in _bases:
                _bases[nom_base] = obtenir_base(nom_base, dossiers, settings)
            _chatbots[profil.nom] = ChatbotRAG(profil, _bases[nom_base], settings)
        return _chatbots[profil.nom]


def profil_de(utilisateur: Utilisateur) -> Profil:
    profil = get_profils().get(utilisateur.profil)
    if profil is None:
        logger.error("Utilisateur %s : profil inconnu %s", utilisateur.identifiant, utilisateur.profil)
        raise HTTPException(status_code=403, detail="Profil de l'utilisateur inconnu")
    return profil


def _ollama_injoignable(erreur: Exception) -> bool:
    return isinstance(erreur, (ConnectionError, httpx.ConnectError))


# ---------------------------------------------------------------------------
# Routes publiques
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
def accueil():
    return RedirectResponse("/ui/")


@app.get("/health")
def health():
    """État de l'API et d'Ollama (modèles téléchargés ou non)."""
    etat = {
        "api": "ok",
        "version": settings.app_version,
        "acces_mode": settings.acces_mode,
        "ollama": "injoignable",
        "modeles": {},
    }
    try:
        r = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=3)
        r.raise_for_status()
        noms = [m["name"] for m in r.json().get("models", [])]
        # "mistral:latest" répond aussi bien à "mistral" qu'à "mistral:latest"
        disponibles = set(noms) | {n.split(":")[0] for n in noms if n.endswith(":latest")}
        etat["ollama"] = "ok"
        etat["modeles"] = {nom: nom in disponibles for nom in (settings.llm_model, settings.embedding_model)}
    except (httpx.HTTPError, ValueError) as erreur:
        logger.warning("Ollama injoignable : %s", erreur)
    etat["statut"] = "ok" if etat["ollama"] == "ok" and all(etat["modeles"].values()) else "degrade"
    return etat


@app.get("/profils")
def liste_profils():
    config = get_profils()
    return {
        "profil_par_defaut": config.profil_par_defaut,
        "profils": [p.model_dump() for p in config.profils.values()],
    }


# ---------------------------------------------------------------------------
# Authentification
# ---------------------------------------------------------------------------

@app.post("/auth/login", response_model=Connexion)
def login(identifiants: Identifiants):
    utilisateur = authentifier(identifiants.identifiant, identifiants.mot_de_passe)
    if utilisateur is None:
        raise HTTPException(status_code=401, detail="Identifiant ou mot de passe incorrect")
    profil = profil_de(utilisateur)
    logger.info("Connexion de %s (profil %s)", utilisateur.identifiant, profil.nom)
    return Connexion(
        jeton=ouvrir_session(utilisateur),
        utilisateur=UtilisateurPublic(**utilisateur.model_dump()),
        profil=profil,
    )


@app.post("/auth/logout", status_code=204)
def logout(jeton: str = Depends(jeton_courant)):
    fermer_session(jeton)


@app.get("/auth/moi", response_model=Connexion)
def moi(jeton: str = Depends(jeton_courant), utilisateur: Utilisateur = Depends(utilisateur_courant)):
    return Connexion(jeton=jeton, utilisateur=UtilisateurPublic(**utilisateur.model_dump()), profil=profil_de(utilisateur))


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

@app.post("/chat", response_model=ReponseChat)
def chat(question: Question, utilisateur: Utilisateur = Depends(utilisateur_courant)):
    # Le profil vient de l'utilisateur connecté, jamais de la requête.
    profil = profil_de(utilisateur)
    try:
        bot = get_chatbot(profil)
        resultat = bot.repondre(question.question, utilisateur.identifiant, utilisateur.nom)
    except Exception as erreur:
        if _ollama_injoignable(erreur):
            logger.error("Ollama injoignable sur %s", settings.ollama_base_url)
            raise HTTPException(
                status_code=503,
                detail="Le service de modèles (Ollama) est injoignable. Vérifiez qu'il est lancé.",
            ) from erreur
        if isinstance(erreur, ollama.ResponseError) and erreur.status_code == 404:
            logger.error("Modèle Ollama manquant : %s", erreur.error)
            raise HTTPException(
                status_code=503,
                detail=f"Modèle Ollama manquant ({erreur.error}). Téléchargez-le avec : ollama pull <modèle>",
            ) from erreur
        logger.exception("Erreur lors de la génération de la réponse")
        raise HTTPException(status_code=500, detail="Erreur lors de la génération de la réponse") from erreur

    return ReponseChat(
        reponse=resultat.reponse,
        sources=resultat.sources,
        outils=[AppelOutilSchema(**vars(a)) for a in resultat.outils],
        profil=profil.nom,
    )


# Interface web servie par l'API : même origine, donc pas de problème de CORS.
app.mount("/ui", StaticFiles(directory=BASE_DIR / "interface", html=True), name="ui")
