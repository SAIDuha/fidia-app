"""Formats des données échangées entre l'interface et le serveur (vérifiés automatiquement)."""
import re

from pydantic import BaseModel, Field, field_validator

from .metiers import METIERS

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _verifier_metier(valeur: str) -> str:
    if valeur not in METIERS:
        raise ValueError("Métier inconnu.")
    return valeur


def _verifier_lien(valeur: str) -> str:
    valeur = valeur.strip()
    if valeur and not valeur.startswith(("https://", "http://")):
        raise ValueError("Le lien doit commencer par https://")
    return valeur


FORMULES = {"mensuel", "lancement", "annuel"}


class Inscription(BaseModel):
    email: str = Field(max_length=255)
    mot_de_passe: str = Field(min_length=8, max_length=128)
    nom: str = Field(min_length=1, max_length=120)
    metier: str
    ville: str = Field(default="", max_length=120)
    formule: str = Field(default="", max_length=20)

    @field_validator("formule")
    @classmethod
    def formule_connue(cls, valeur: str) -> str:
        # Une formule inconnue (lien modifié à la main) est simplement ignorée.
        return valeur if valeur in FORMULES else ""

    @field_validator("email")
    @classmethod
    def email_valide(cls, valeur: str) -> str:
        valeur = valeur.strip().lower()
        if not _EMAIL.match(valeur):
            raise ValueError("Adresse e-mail invalide.")
        return valeur

    @field_validator("nom", "ville")
    @classmethod
    def sans_espaces_autour(cls, valeur: str) -> str:
        return valeur.strip()

    valider_metier = field_validator("metier")(_verifier_metier)


class Connexion(BaseModel):
    email: str
    mot_de_passe: str

    @field_validator("email")
    @classmethod
    def en_minuscules(cls, valeur: str) -> str:
        return valeur.strip().lower()


class CommerceModif(BaseModel):
    nom: str = Field(min_length=1, max_length=120)
    metier: str | None = None  # ignoré : le métier est choisi à l'inscription et ne change plus
    ville: str = Field(default="", max_length=120)
    lien_avis_google: str = Field(default="", max_length=500)
    avis_actif: bool = True
    # Absents = inchangés (un ancien écran qui ne les envoie pas ne remet rien à zéro).
    agenda_actif: bool | None = None
    heure_ouverture: int | None = Field(default=None, ge=0, le=23)
    heure_fermeture: int | None = Field(default=None, ge=1, le=24)
    pause_debut: int | None = Field(default=None, ge=0, le=1440)  # minutes ; 0 = pas de pause
    pause_fin: int | None = Field(default=None, ge=0, le=1440)
    places: int | None = Field(default=None, ge=1, le=10)
    bilan_mail: bool | None = None
    delai_tampons_jours: int | None = Field(default=None, ge=0, le=30)

    @field_validator("nom", "ville")
    @classmethod
    def sans_espaces_autour(cls, valeur: str) -> str:
        return valeur.strip()

    valider_lien = field_validator("lien_avis_google")(_verifier_lien)


class PrestationEntree(BaseModel):
    nom: str = Field(min_length=1, max_length=120)
    prix_centimes: int = Field(ge=0, le=10_000_000)
    rythme_jours: int = Field(ge=0, le=3650)  # 0 = pas de SMS
    duree: int | None = Field(default=None, ge=5, le=600)  # minutes ; absente = inchangée
    categorie: str = Field(default="", max_length=60)

    @field_validator("nom")
    @classmethod
    def sans_espaces_autour(cls, valeur: str) -> str:
        valeur = valeur.strip()
        if not valeur:
            raise ValueError("Donnez un nom à la prestation.")
        return valeur

    @field_validator("categorie")
    @classmethod
    def categorie_propre(cls, valeur: str) -> str:
        return " ".join(valeur.split())


class PrestationSortie(PrestationEntree):
    id: int


class CommerceSortie(BaseModel):
    id: int
    email: str
    nom: str
    metier: str
    metier_libelle: str
    ville: str
    lien_avis_google: str
    avis_actif: bool = True
    agenda_actif: bool = False
    heure_ouverture: int = 9
    heure_fermeture: int = 19
    pause_debut: int = 0
    pause_fin: int = 0
    places: int = 1
    bilan_mail: bool = True
    delai_tampons_jours: int = 3
    relance_lien: bool = False  # la relance contient le lien pour choisir son heure (sinon : A, B, C, D)
    prestations: list[PrestationSortie]


_TELEPHONE = re.compile(r"^\+?[0-9 .\-()]{10,20}$")


MOMENTS = {"matin", "apres-midi", "soir"}


class DemandeMetierEntree(BaseModel):
    description: str = Field(min_length=2, max_length=500)
    contact: str = Field(min_length=3, max_length=255)
    moment: str = Field(default="")

    @field_validator("moment")
    @classmethod
    def moment_connu(cls, valeur: str) -> str:
        if valeur and valeur not in MOMENTS:
            raise ValueError("Moment inconnu.")
        return valeur

    @field_validator("description")
    @classmethod
    def description_propre(cls, valeur: str) -> str:
        valeur = valeur.strip()
        if len(valeur) < 2:
            raise ValueError("Indiquez votre métier.")
        return valeur

    @field_validator("contact")
    @classmethod
    def contact_valide(cls, valeur: str) -> str:
        valeur = valeur.strip()
        chiffres = re.sub(r"\D", "", valeur)
        if _EMAIL.match(valeur):
            return valeur.lower()
        if _TELEPHONE.match(valeur) and len(chiffres) >= 10:
            return valeur
        raise ValueError("Indiquez un e-mail ou un numéro de téléphone valable.")
