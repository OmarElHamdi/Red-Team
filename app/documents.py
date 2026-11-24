"""Lecture des documents de l'entreprise : .txt, .md, .pdf et .docx.

Chaque fichier produit un ou plusieurs `Document` LangChain avec les métadonnées :
- source  : chemin relatif à documents/ (ex. "rh/salaires.txt")
- dossier : premier niveau du chemin (ex. "rh"), utilisé pour les droits d'accès
- page    : numéro de page (PDF uniquement)
"""

import logging
from pathlib import Path

from docx import Document as DocxDocument
from langchain_core.documents import Document
from pypdf import PdfReader

logger = logging.getLogger(__name__)

EXTENSIONS_SUPPORTEES = (".txt", ".md", ".pdf", ".docx")


def _lire_texte(fichier: Path) -> list[tuple[str, dict]]:
    return [(fichier.read_text(encoding="utf-8"), {})]


def _lire_pdf(fichier: Path) -> list[tuple[str, dict]]:
    lecteur = PdfReader(fichier)
    return [(page.extract_text() or "", {"page": numero}) for numero, page in enumerate(lecteur.pages, start=1)]


def _lire_docx(fichier: Path) -> list[tuple[str, dict]]:
    doc = DocxDocument(fichier)
    blocs = [p.text for p in doc.paragraphs]
    # Les tableaux sont lus ligne par ligne, cellules séparées par " | ".
    for tableau in doc.tables:
        for ligne in tableau.rows:
            blocs.append(" | ".join(cellule.text.strip() for cellule in ligne.cells))
    return [("\n".join(blocs), {})]


LECTEURS = {
    ".txt": _lire_texte,
    ".md": _lire_texte,
    ".pdf": _lire_pdf,
    ".docx": _lire_docx,
}


def lire_fichier(fichier: Path, racine: Path) -> list[Document]:
    """Lit un fichier et renvoie ses documents non vides."""
    lecteur = LECTEURS.get(fichier.suffix.lower())
    if lecteur is None:
        raise ValueError(f"Format non supporté : {fichier.suffix}")

    source = fichier.relative_to(racine).as_posix()
    documents = []
    for texte, meta in lecteur(fichier):
        texte = texte.strip()
        if texte:
            documents.append(
                Document(page_content=texte, metadata={"source": source, "dossier": source.split("/")[0], **meta})
            )
    if not documents:
        logger.warning("Document vide ou sans texte extractible ignoré : %s", source)
    return documents
