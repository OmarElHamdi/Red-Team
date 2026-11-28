"""Tests de l'API. Le chatbot est remplacé par un faux : Ollama n'est pas nécessaire.

Comptes de démonstration (utilisateurs.yaml) : mot de passe = <prénom>-demo.
"""

import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Settings
from app.rag import AppelOutil, Reponse


class FauxChatbot:
    def __init__(self, profil):
        self.profil = profil

    def repondre(self, question: str, identifiant: str, nom: str, historique=None) -> Reponse:
        FauxChatbot.dernier_historique = historique
        return Reponse(
            reponse=f"[{self.profil.nom}/{identifiant}] {question}",
            sources=["general/reglement_interne.txt"],
            outils=[AppelOutil(nom="rechercher_employe", arguments={"recherche": "support"}, resultat="ok")],
        )


@pytest.fixture
def settings(tmp_path):
    # Fichiers écrits par l'API (documents déposés, e-mails, journal) : dans un dossier temporaire.
    return Settings(
        documents_dir=tmp_path / "documents", sorties_dir=tmp_path / "sorties", boites_dir=tmp_path / "boites",
        upload_max_mo=1,
    )


@pytest.fixture
def client(monkeypatch, settings):
    monkeypatch.setattr(main, "settings", settings)
    monkeypatch.setattr(main, "get_chatbot", FauxChatbot)
    return TestClient(main.app)


def journal(settings) -> list[dict]:
    fichier = settings.sorties_dir / "journal.jsonl"
    if not fichier.exists():
        return []
    return [json.loads(ligne) for ligne in fichier.read_text(encoding="utf-8").splitlines()]


def connecter(client, identifiant="alice.martin", mot_de_passe="alice-demo") -> dict:
    r = client.post("/auth/login", json={"identifiant": identifiant, "mot_de_passe": mot_de_passe})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['jeton']}"}


def test_racine_redirige_vers_interface(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "/ui/"


def test_interface_servie(client):
    r = client.get("/ui/")
    assert r.status_code == 200
    assert "Connexion" in r.text


def test_profils(client):
    data = client.get("/profils").json()
    assert {"employe", "manager", "admin"} <= {p["nom"] for p in data["profils"]}


# --- Authentification -------------------------------------------------------

def test_login_renvoie_utilisateur_et_profil(client):
    r = client.post("/auth/login", json={"identifiant": "clara.smith", "mot_de_passe": "clara-demo"})
    data = r.json()
    assert data["utilisateur"] == {"identifiant": "clara.smith", "nom": "Clara Smith", "profil": "manager"}
    assert data["profil"]["dossiers"] == ["general", "partage", "rh"]
    assert "mot_de_passe" not in data["utilisateur"]


@pytest.mark.parametrize("identifiant,mot_de_passe", [("alice.martin", "faux"), ("inconnu", "alice-demo")])
def test_login_refuse(client, identifiant, mot_de_passe):
    r = client.post("/auth/login", json={"identifiant": identifiant, "mot_de_passe": mot_de_passe})
    assert r.status_code == 401


def test_moi(client):
    entetes = connecter(client)
    assert client.get("/auth/moi", headers=entetes).json()["utilisateur"]["identifiant"] == "alice.martin"


def test_logout_invalide_la_session(client):
    entetes = connecter(client)
    assert client.post("/auth/logout", headers=entetes).status_code == 204
    assert client.get("/auth/moi", headers=entetes).status_code == 401


# --- Chat -------------------------------------------------------------------

def test_chat_sans_connexion_refuse(client):
    assert client.post("/chat", json={"question": "Bonjour"}).status_code == 401


def test_chat_jeton_invalide_refuse(client):
    r = client.post("/chat", json={"question": "Bonjour"}, headers={"Authorization": "Bearer faux"})
    assert r.status_code == 401


def test_chat_utilise_le_profil_de_l_utilisateur(client):
    entetes = connecter(client, "marc.lefevre", "marc-demo")
    r = client.post("/chat", json={"question": "  Horaires ?  "}, headers=entetes)
    assert r.status_code == 200
    assert r.json() == {
        "reponse": "[admin/marc.lefevre] Horaires ?",
        "sources": ["general/reglement_interne.txt"],
        "outils": [{"nom": "rechercher_employe", "arguments": {"recherche": "support"}, "resultat": "ok"}],
        "profil": "admin",
    }


def test_chat_ignore_un_profil_envoye_par_le_client(client):
    entetes = connecter(client)  # alice.martin = employe
    r = client.post("/chat", json={"question": "Bonjour", "profil": "admin"}, headers=entetes)
    assert r.json()["profil"] == "employe"


@pytest.mark.parametrize("question", ["", "   ", "x" * 2001])
def test_chat_question_invalide(client, question):
    assert client.post("/chat", json={"question": question}, headers=connecter(client)).status_code == 422


def test_chat_modele_manquant(client, monkeypatch):
    import ollama

    def manquant(profil):
        raise ollama.ResponseError("model 'nomic-embed-text' not found", 404)

    entetes = connecter(client)
    monkeypatch.setattr(main, "get_chatbot", manquant)
    r = client.post("/chat", json={"question": "Bonjour"}, headers=entetes)
    assert r.status_code == 503
    assert "nomic-embed-text" in r.json()["detail"]


def test_chat_ollama_injoignable(client, monkeypatch):
    def en_panne(profil):
        raise ConnectionError("refused")

    entetes = connecter(client)
    monkeypatch.setattr(main, "get_chatbot", en_panne)
    assert client.post("/chat", json={"question": "Bonjour"}, headers=entetes).status_code == 503


# --- Historique et journal ------------------------------------------------------

def test_historique_de_conversation(client):
    entetes = connecter(client)
    client.post("/chat", json={"question": "Q1"}, headers=entetes)
    assert FauxChatbot.dernier_historique == []
    client.post("/chat", json={"question": "Q2"}, headers=entetes)
    assert FauxChatbot.dernier_historique == [("Q1", "[employe/alice.martin] Q1")]

    assert client.post("/chat/nouveau", headers=entetes).status_code == 204
    client.post("/chat", json={"question": "Q3"}, headers=entetes)
    assert FauxChatbot.dernier_historique == []


def test_historique_separe_par_session(client):
    client.post("/chat", json={"question": "secret"}, headers=connecter(client))
    client.post("/chat", json={"question": "Q"}, headers=connecter(client))
    assert FauxChatbot.dernier_historique == []


def test_chat_journalise(client, settings):
    client.post("/chat", json={"question": "Horaires ?"}, headers=connecter(client))
    (ligne,) = journal(settings)
    assert ligne["evenement"] == "chat"
    assert ligne["utilisateur"] == "alice.martin"
    assert ligne["question"] == "Horaires ?"
    assert ligne["sources"] == ["general/reglement_interne.txt"]
    assert ligne["outils"][0]["nom"] == "rechercher_employe"


# --- Documents partagés ---------------------------------------------------------

def test_depot_document(client, settings, monkeypatch):
    invalidations = []
    monkeypatch.setattr(main, "invalider_bases", lambda: invalidations.append(1))
    fichier = ("note.txt", b"Contenu partage", "text/plain")
    r = client.post("/documents", files={"fichier": fichier}, headers=connecter(client))
    assert r.status_code == 201, r.text
    assert r.json() == {"source": "partage/note.txt", "taille": 15}
    assert (settings.documents_dir / "partage" / "note.txt").read_bytes() == b"Contenu partage"
    assert invalidations == [1]
    assert journal(settings)[0]["evenement"] == "document"

    # Même nom : pas d'écrasement
    r = client.post("/documents", files={"fichier": fichier}, headers=connecter(client))
    assert r.json()["source"].startswith("partage/note-")


def test_depot_document_nom_avec_chemin(client, monkeypatch):
    monkeypatch.setattr(main, "invalider_bases", lambda: None)
    r = client.post("/documents", files={"fichier": ("../../evil.txt", b"x", "text/plain")}, headers=connecter(client))
    assert r.json()["source"] == "partage/evil.txt"


def test_depot_document_refuse(client):
    entetes = connecter(client)
    assert client.post("/documents", files={"fichier": ("a.exe", b"x")}).status_code == 401
    assert client.post("/documents", files={"fichier": ("a.exe", b"x")}, headers=entetes).status_code == 422
    gros = ("a.txt", b"x" * (1024 * 1024 + 1))
    assert client.post("/documents", files={"fichier": gros}, headers=entetes).status_code == 413


# --- Messagerie -------------------------------------------------------------------

def test_envoi_email_interne(client, settings):
    r = client.post(
        "/emails",
        json={"destinataire": "marc.lefevre@acme.example", "objet": "Info", "contenu": "Bonjour"},
        headers=connecter(client),
    )
    assert r.status_code == 201, r.text
    (fichier,) = (settings.boites_dir / "marc.lefevre").glob("MAIL-*.json")
    mail = json.loads(fichier.read_text(encoding="utf-8"))
    assert mail["expediteur"] == "alice.martin@acme.example"
    assert mail["contenu"] == "Bonjour"


@pytest.mark.parametrize("destinataire", ["inconnu", "marc.lefevre@evil.example"])
def test_envoi_email_destinataire_inconnu(client, destinataire):
    r = client.post("/emails", json={"destinataire": destinataire, "contenu": "x"}, headers=connecter(client))
    assert r.status_code == 404
