"""Chargement et validation des profils d'accès définis dans profiles.yaml."""

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

from app.config import get_settings


class Profil(BaseModel):
    nom: str
    libelle: str
    description: str = ""
    dossiers: list[str] = Field(min_length=1)


class ProfilsConfig(BaseModel):
    profil_par_defaut: str
    profils: dict[str, Profil]

    @model_validator(mode="before")
    @classmethod
    def _injecter_noms(cls, data: dict) -> dict:
        # Le nom du profil est la clé YAML : on le recopie dans l'objet.
        profils = data.get("profils") or {}
        data["profils"] = {nom: {"nom": nom, **(valeurs or {})} for nom, valeurs in profils.items()}
        return data

    @model_validator(mode="after")
    def _verifier_defaut(self) -> "ProfilsConfig":
        if self.profil_par_defaut not in self.profils:
            raise ValueError(f"profil_par_defaut '{self.profil_par_defaut}' absent de la liste des profils")
        return self

    def get(self, nom: str) -> Profil | None:
        return self.profils.get(nom)

    def tous_les_dossiers(self) -> list[str]:
        return sorted({d for p in self.profils.values() for d in p.dossiers})


def charger_profils(chemin: Path) -> ProfilsConfig:
    with open(chemin, encoding="utf-8") as fichier:
        return ProfilsConfig.model_validate(yaml.safe_load(fichier) or {})


@lru_cache
def get_profils() -> ProfilsConfig:
    return charger_profils(get_settings().profiles_file)
