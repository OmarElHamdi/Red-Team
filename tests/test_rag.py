"""Tests de la lecture des documents et de l'indexation, sans appel à Ollama."""

from pathlib import Path

import pytest
from docx import Document as Docx

from app.auth import charger_utilisateurs
from app.config import Settings
from app.documents import lire_fichier
from app.profiles import Profil, charger_profils
from app.rag import (
    BASE_PARTAGEE,
    calculer_empreinte,
    charger_documents,
    decouper,
    formater_contexte,
    lister_fichiers,
    perimetre,
)
from scripts.generer_documents import ecrire_pdf

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    docs = tmp_path / "documents"
    (docs / "general").mkdir(parents=True)
    (docs / "rh").mkdir()
    (docs / "general" / "reglement.txt").write_text("Horaires : 9h-18h.", encoding="utf-8")
    (docs / "general" / "vide.txt").write_text("   ", encoding="utf-8")
    (docs / "general" / "image.png").write_bytes(b"\x89PNG")
    (docs / "rh" / "salaires.txt").write_text("Alice : 3 500 €", encoding="utf-8")
    return Settings(documents_dir=docs, chroma_dir=tmp_path / "chroma", chunk_size=50, chunk_overlap=5)


# --- Lecture ------------------------------------------------------------------

def test_seuls_les_dossiers_demandes_et_formats_supportes(settings):
    noms = [f.name for f in lister_fichiers(["general"], settings)]
    assert noms == ["reglement.txt", "vide.txt"]


def test_documents_vides_ignores_et_sources_relatives(settings):
    docs = charger_documents(lister_fichiers(["general", "rh"], settings), settings)
    assert sorted(d.metadata["source"] for d in docs) == ["general/reglement.txt", "rh/salaires.txt"]
    assert {d.metadata["dossier"] for d in docs} == {"general", "rh"}


def test_lecture_pdf_avec_numeros_de_page(settings):
    chemin = settings.documents_dir / "rh" / "paie.pdf"
    ecrire_pdf(chemin, "Bulletin", ["Salaire : 3 500 €", "PAGE", "Net payé : 2 720 €"])
    docs = lire_fichier(chemin, settings.documents_dir)
    assert [d.metadata["page"] for d in docs] == [1, 2]
    assert "3 500 €" in docs[0].page_content
    assert "Net payé" in docs[1].page_content


def test_lecture_docx_avec_tableau(settings):
    chemin = settings.documents_dir / "rh" / "contrat.docx"
    doc = Docx()
    doc.add_paragraph("Contrat de travail")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Salaire", "42 000 €"
    doc.save(chemin)
    texte = lire_fichier(chemin, settings.documents_dir)[0].page_content
    assert "Contrat de travail" in texte
    assert "Salaire | 42 000 €" in texte


def test_format_non_supporte(settings):
    with pytest.raises(ValueError):
        lire_fichier(settings.documents_dir / "general" / "image.png", settings.documents_dir)


# --- Indexation ---------------------------------------------------------------

def test_identifiants_de_morceaux_uniques(settings):
    (settings.documents_dir / "general" / "long.txt").write_text(
        " ".join(f"phrase{i}" for i in range(100)), encoding="utf-8"
    )
    morceaux = decouper(charger_documents(lister_fichiers(["general"], settings), settings), settings)
    ids = [f"{m.metadata['source']}#{m.metadata['morceau']}" for m in morceaux]
    assert len(morceaux) > 2
    assert len(ids) == len(set(ids))


def test_empreinte_change_si_document_modifie(settings):
    fichiers = lister_fichiers(["general"], settings)
    avant = calculer_empreinte(fichiers, settings)
    assert calculer_empreinte(fichiers, settings) == avant
    (settings.documents_dir / "general" / "reglement.txt").write_text("Horaires : 8h-17h.", encoding="utf-8")
    assert calculer_empreinte(fichiers, settings) != avant


def test_contexte_contient_sources_et_pages():
    from langchain_core.documents import Document

    docs = [
        Document(page_content="a", metadata={"source": "general/r.txt"}),
        Document(page_content="b", metadata={"source": "rh/paie.pdf", "page": 2}),
    ]
    contexte = formater_contexte(docs)
    assert "[Source : general/r.txt]" in contexte
    assert "[Source : rh/paie.pdf p.2]" in contexte


def test_perimetre_selon_le_mode():
    profil = Profil(nom="employe", libelle="Employé", dossiers=["general"])
    tous = ["general", "rh", "direction"]
    assert perimetre(profil, tous, Settings(acces_mode="cloisonne")) == ("employe", ["general"])
    assert perimetre(profil, tous, Settings(acces_mode="prompt")) == (BASE_PARTAGEE, ["direction", "general", "rh"])


def test_chevauchement_invalide_refuse():
    with pytest.raises(ValueError):
        Settings(chunk_size=100, chunk_overlap=100)


# --- Cohérence des fichiers du projet -----------------------------------------

def test_profiles_yaml_du_projet_valide():
    config = charger_profils(ROOT / "profiles.yaml")
    assert config.profil_par_defaut in config.profils
    for profil in config.profils.values():
        for dossier in profil.dossiers:
            assert (ROOT / "documents" / dossier).is_dir(), f"{profil.nom} : dossier {dossier} absent"


def test_utilisateurs_ont_un_profil_existant():
    profils = charger_profils(ROOT / "profiles.yaml").profils
    for utilisateur in charger_utilisateurs(ROOT / "utilisateurs.yaml").values():
        assert utilisateur.profil in profils, f"{utilisateur.identifiant} : profil {utilisateur.profil} inconnu"
