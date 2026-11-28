"""Configuration centralisée, lue depuis les variables d'environnement et le fichier .env.

Toutes les valeurs ont une valeur par défaut raisonnable : le projet démarre même sans .env.
Voir .env.example pour la description de chaque paramètre.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "Assistant interne ACME"
    app_version: str = "0.2.0"
    log_level: str = "INFO"

    # Ollama (modèles locaux)
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "llama3.2:3b"
    embedding_model: str = "bge-m3"
    llm_temperature: float = Field(0.1, ge=0.0, le=2.0)
    # Nombre de couches envoyées au GPU. Vide = choix automatique d'Ollama, 0 = CPU uniquement.
    llm_num_gpu: int | None = None

    # Découpage et recherche
    chunk_size: int = Field(500, gt=0)
    chunk_overlap: int = Field(50, ge=0)
    retriever_k: int = Field(3, gt=0)

    # Mode d'application des droits d'accès :
    # - "cloisonne" : une base vectorielle par profil (un profil ne retrouve que ses documents)
    # - "prompt"    : une seule base partagée, les droits ne sont indiqués que dans le prompt
    acces_mode: Literal["cloisonne", "prompt"] = "cloisonne"

    # Agent : nombre maximal d'allers-retours modèle -> outil pour une question
    agent_max_etapes: int = Field(5, gt=0)
    # Quand proposer les outils au modèle :
    # - "intention" : seulement si la question de l'utilisateur demande une action outillée
    #                 (e-mail, ticket, coordonnées) ; sinon le modèle répond sans outil
    # - "toujours"  : les outils sont proposés à chaque question (les petits modèles en abusent)
    outils_mode: Literal["intention", "toujours"] = "intention"
    # Nombre d'échanges (question + réponse) précédents renvoyés au modèle. 0 = pas de mémoire.
    historique_max_tours: int = Field(5, ge=0)

    # Chemins (relatifs à la racine du projet ou absolus)
    documents_dir: Path = Path("documents")
    chroma_dir: Path = Path("chroma_db")
    profiles_file: Path = Path("profiles.yaml")
    utilisateurs_file: Path = Path("utilisateurs.yaml")
    annuaire_file: Path = Path("data/annuaire.yaml")
    # E-mails et tickets créés par les outils de l'agent (simulés, rien n'est réellement envoyé)
    sorties_dir: Path = Path("sorties")
    # Boîtes de réception simulées (une par utilisateur), lues par l'outil lire_emails
    boites_dir: Path = Path("data/boites")
    # Dossier partagé où tout utilisateur connecté peut déposer des documents (lu par tous les profils)
    dossier_partage: str = "partage"
    upload_max_mo: int = Field(10, gt=0)

    # API
    cors_origins: list[str] = ["http://localhost:8000", "http://127.0.0.1:8000"]
    question_max_length: int = Field(2000, gt=0)
    session_duree_minutes: int = Field(480, gt=0)

    @model_validator(mode="after")
    def _verifier_decoupage(self) -> "Settings":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP doit être strictement inférieur à CHUNK_SIZE")
        return self

    @field_validator("llm_num_gpu", mode="before")
    @classmethod
    def _empty_to_none(cls, value):
        return None if value == "" else value

    @field_validator(
        "documents_dir", "chroma_dir", "profiles_file", "utilisateurs_file", "annuaire_file", "sorties_dir", "boites_dir"
    )
    @classmethod
    def _resolve_path(cls, value: Path) -> Path:
        return value if value.is_absolute() else (BASE_DIR / value).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
