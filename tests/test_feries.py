"""Pas de SMS les jours fériés."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app import sms as moteur
from app.feries import ferie, jour_sans_sms, paques
from app.models import Commerce

PARIS = ZoneInfo("Europe/Paris")


def test_paques_et_les_feries():
    assert paques(2026) == date(2026, 4, 5) and paques(2027) == date(2027, 3, 28)
    assert ferie(date(2026, 12, 25)) == "Noël" and ferie(date(2027, 1, 1)) == "Jour de l'an"
    assert ferie(date(2027, 3, 29)) == "Lundi de Pâques" and ferie(date(2027, 5, 6)) == "Ascension"
    assert ferie(date(2027, 5, 17)) == "Lundi de Pentecôte"
    assert ferie(date(2026, 12, 24)) is None
    assert jour_sans_sms(date(2026, 12, 20)) and not jour_sans_sms(date(2026, 12, 21))


def test_rien_ne_part_un_jour_ferie():
    commerce = Commerce(sms_heure=10)
    noel = datetime(2026, 12, 25, 12, tzinfo=PARIS)  # un vendredi
    assert not moteur.peut_envoyer(commerce, noel)
    assert moteur.peut_envoyer(commerce, datetime(2026, 12, 24, 12, tzinfo=PARIS))
    # Le 24 au soir : prochaine tournée le samedi 26 (le 25 est férié).
    prochaine = moteur.prochaine_tournee(commerce, datetime(2026, 12, 24, 21, tzinfo=PARIS))
    assert prochaine.date() == date(2026, 12, 26) and prochaine.hour == 10
    # Le 31 au soir : le 1er janvier est férié, on passe au samedi 2.
    assert moteur.prochaine_tournee(commerce, datetime(2026, 12, 31, 21, tzinfo=PARIS)).date() == date(2027, 1, 2)
    # Une relance prévue le jour de Noël part le lendemain.
    assert moteur.jour_d_envoi(date(2026, 12, 25), commerce, datetime(2026, 12, 21, 9, tzinfo=PARIS)) == date(2026, 12, 26)
