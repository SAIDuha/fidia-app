"""Le rythme appris de chaque client."""
from datetime import date, timedelta

from app.rythme import delai_relance, rythme_appris


def jours(*ecarts):
    d = [date(2026, 1, 1)]
    for e in ecarts:
        d.append(d[-1] + timedelta(days=e))
    return d


def test_il_faut_3_visites():
    assert rythme_appris(jours(20), 28) is None
    assert rythme_appris(jours(18, 21, 19, 19), 28) == 19


def test_une_visite_exceptionnelle_ne_fausse_pas_tout():
    assert rythme_appris(jours(19, 20, 60, 19), 28) == 20


def test_garde_fous():
    assert rythme_appris(jours(2, 2, 3), 28) == 14     # au moins la moitié de la prestation
    assert rythme_appris(jours(90, 95), 28) == 56      # au plus le double
    assert rythme_appris([date(2026, 1, 1)] * 4, 28) is None  # le même jour ne compte qu'une fois


def test_delai_de_relance():
    assert delai_relance(None, 28) == 28   # pas encore appris : la prestation
    assert delai_relance(19, 28) == 21     # son rythme + 10 %
    assert delai_relance(19, 0) == 0       # prestation sans relance : jamais
