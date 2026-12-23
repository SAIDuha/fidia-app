"""Prépare une base de test vide, avec l'ancien format des tables, avant de charger l'application.

On vérifie ainsi la petite migration automatique (colonnes ajoutées au démarrage) sur une base
qui ressemble à celle d'un commerçant déjà inscrit.
"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

DOSSIER = Path(tempfile.mkdtemp(prefix="fidia-tests-"))
FICHIER = DOSSIER / "test.db"
# FIDIA_TEST_PG=postgresql://… : les mêmes tests sur un vrai Postgres (base VIDÉE à chaque fois, jamais la vraie !).
POSTGRES = os.environ.get("FIDIA_TEST_PG", "")
if POSTGRES and "test" not in POSTGRES.rsplit("/", 1)[-1]:
    raise SystemExit("FIDIA_TEST_PG : le nom de la base doit contenir « test », car elle est vidée.")
os.environ["DATABASE_URL"] = POSTGRES or f"sqlite:///{FICHIER}"
os.environ["SECRET_KEY"] = "cle-de-test-uniquement-assez-longue-pour-jwt-1234567890"
os.environ["COOKIE_SECURE"] = "false"
os.environ["URL_PUBLIQUE"] = ""
os.environ["SMS_MODE"] = "simulation"
os.environ["SMS_TOURNEE_MINUTES"] = "0"  # en test, la tournée se lance à la main
os.environ["SMS_QUOTA_MOIS"] = "300"
os.environ["VERIFIER_DNS_EMAIL"] = "false"  # pas de DNS dans les tests
os.environ["CONTROLE_TAMPONS"] = "false"  # anti-triche testé à part (tests/test_triche.py)
# Les tests ne touchent jamais au vrai compte OVH ni à une vraie boîte mail, même si .env en contient.
for _cle in ("OVH_APPLICATION_KEY", "OVH_APPLICATION_SECRET", "OVH_CONSUMER_KEY", "OVH_SMS_COMPTE",
             "OVH_EXPEDITEUR", "EDITEUR_ADRESSE", "EDITEUR_TELEPHONE", "CONTACT_EMAIL", "SMTP_HOTE", "SMTP_UTILISATEUR", "SMTP_MOT_DE_PASSE", "SMS_CLE_ENTRANT", "SAUVEGARDE_CLE"):
    os.environ[_cle] = ""
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Une base « d'avant » : sans catégorie, sans formule, sans réglages d'affiche.
if not POSTGRES:
  with sqlite3.connect(FICHIER) as cx:
      cx.executescript(
          """
          CREATE TABLE commerces (
            id INTEGER PRIMARY KEY, email VARCHAR(255) UNIQUE, mot_de_passe_hash VARCHAR(255),
            nom VARCHAR(120), metier VARCHAR(40), ville VARCHAR(120), lien_avis_google VARCHAR(500),
            cree_le DATETIME
          );
          CREATE TABLE prestations (
            id INTEGER PRIMARY KEY, commerce_id INTEGER REFERENCES commerces(id) ON DELETE CASCADE,
            nom VARCHAR(120), prix_centimes INTEGER, rythme_jours INTEGER
          );
          INSERT INTO commerces VALUES (1, 'ancien@test.fr', 'x', 'Ancien Salon', 'barbier', 'Lyon', '', NULL);
          INSERT INTO prestations VALUES (1, 1, 'Coupe', 2500, 28);
          """
      )
else:
    import psycopg
    with psycopg.connect(POSTGRES, autocommit=True) as cx:
        cx.execute("DROP SCHEMA public CASCADE")
        cx.execute("CREATE SCHEMA public")

from fastapi.testclient import TestClient  # noqa: E402

from app import anti_essais  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def compteurs_a_zero():
    anti_essais._erreurs.clear()
    yield
    anti_essais._erreurs.clear()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


_numero = {"n": 0}


@pytest.fixture
def connecte(client):
    """Un client avec un commerce tout neuf (onglerie), déjà connecté."""
    _numero["n"] += 1
    from aide import inscrire
    reponse = inscrire(client, {
        "email": f"lina{_numero['n']}@test.fr", "mot_de_passe": "motdepasse",
        "nom": "Lina Ongles", "metier": "onglerie", "ville": "Strasbourg",
    })
    assert reponse.status_code == 201, reponse.text
    return client
