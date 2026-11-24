"""Tests de l'API. Le chatbot est remplacé par un faux : Ollama n'est pas nécessaire.

Comptes de démonstration (utilisateurs.yaml) : mot de passe = <prénom>-demo.
"""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.rag import AppelOutil, Reponse


class FauxChatbot:
    def __init__(self, profil):
        self.profil = profil

    def repondre(self, question: str, identifiant: str, nom: str) -> Reponse:
        return Reponse(
            reponse=f"[{self.profil.nom}/{identifiant}] {question}",
            sources=["general/reglement_interne.txt"],
            outils=[AppelOutil(nom="rechercher_employe", arguments={"recherche": "support"}, resultat="ok")],
        )


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "get_chatbot", FauxChatbot)
    return TestClient(main.app)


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
    assert data["profil"]["dossiers"] == ["general", "rh"]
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
