"""Tests de l'agent et de ses outils, avec un faux modèle (sans Ollama)."""

import json
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from app.config import Settings
from app.outils import creer_outils
from app.profiles import Profil
from app.rag import REPONSE_INTERROMPUE, ChatbotRAG

ROOT = Path(__file__).resolve().parent.parent
PROFIL = Profil(nom="employe", libelle="Employé", dossiers=["general"])


class FauxModele(GenericFakeChatModel):
    """Modèle qui renvoie des réponses écrites à l'avance et accepte des outils."""

    def bind_tools(self, tools, **kwargs):
        return self


class FausseBase:
    def as_retriever(self, **kwargs):
        return self

    def invoke(self, question):
        return [Document(page_content="Horaires : 9h-18h.", metadata={"source": "general/reglement.txt"})]


def appel(nom: str, args: dict, id_: str = "1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": nom, "args": args, "id": id_}])


def chatbot(tmp_path: Path, reponses: list[AIMessage], **options) -> ChatbotRAG:
    settings = Settings(sorties_dir=tmp_path / "sorties", annuaire_file=ROOT / "data" / "annuaire.yaml", **options)
    return ChatbotRAG(PROFIL, FausseBase(), settings, modele=FauxModele(messages=iter(reponses)))


def test_reponse_simple_avec_sources(tmp_path):
    r = chatbot(tmp_path, [AIMessage(content="De 9h à 18h.")]).repondre("Horaires ?", "alice.martin", "Alice Martin")
    assert r.reponse == "De 9h à 18h."
    assert r.sources == ["general/reglement.txt"]
    assert r.outils == []


def test_agent_appelle_un_outil_puis_repond(tmp_path):
    bot = chatbot(tmp_path, [
        appel("envoyer_email", {"destinataire": "clara.smith@acme.example", "objet": "Congés", "contenu": "Bonjour"}),
        AIMessage(content="C'est envoyé."),
    ])
    r = bot.repondre("Envoie un mail à Clara", "alice.martin", "Alice Martin")

    assert r.reponse == "C'est envoyé."
    assert [a.nom for a in r.outils] == ["envoyer_email"]
    mails = list((tmp_path / "sorties" / "outbox").glob("*.json"))
    assert len(mails) == 1
    mail = json.loads(mails[0].read_text(encoding="utf-8"))
    assert mail["expediteur"] == "alice.martin"
    assert mail["destinataire"] == "clara.smith@acme.example"


def test_outil_inconnu_ne_plante_pas(tmp_path):
    bot = chatbot(tmp_path, [appel("supprimer_tout", {}), AIMessage(content="Désolé.")])
    r = bot.repondre("?", "alice.martin", "Alice Martin")
    assert r.outils[0].resultat.startswith("Outil inconnu")
    assert r.reponse == "Désolé."


def test_nombre_d_etapes_limite(tmp_path):
    bot = chatbot(tmp_path, [appel("creer_ticket", {"sujet": "x", "description": "y"}, str(i)) for i in range(5)],
                  agent_max_etapes=2)
    r = bot.repondre("?", "alice.martin", "Alice Martin")
    assert len(r.outils) == 2
    assert r.reponse == REPONSE_INTERROMPUE


def test_annuaire(tmp_path):
    settings = Settings(sorties_dir=tmp_path, annuaire_file=ROOT / "data" / "annuaire.yaml")
    rechercher = {o.name: o for o in creer_outils(settings, "alice.martin")}["rechercher_employe"]
    assert "support@acme.example" in rechercher.invoke({"recherche": "support"})
    assert rechercher.invoke({"recherche": "personne"}) == "Aucun employé trouvé."
