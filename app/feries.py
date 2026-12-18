"""Les jours fériés en France métropolitaine : aucun SMS commercial ces jours-là, comme le dimanche."""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache


def paques(annee: int) -> date:
    """Le dimanche de Pâques (calcul grégorien de Meeus/Jones/Butcher)."""
    a, b, c = annee % 19, annee // 100, annee % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    mois = (h + l - 7 * m + 114) // 31
    jour = ((h + l - 7 * m + 114) % 31) + 1
    return date(annee, mois, jour)


@lru_cache(maxsize=32)
def feries(annee: int) -> dict[date, str]:
    p = paques(annee)
    return {
        date(annee, 1, 1): "Jour de l'an",
        p + timedelta(days=1): "Lundi de Pâques",
        date(annee, 5, 1): "Fête du Travail",
        date(annee, 5, 8): "Victoire 1945",
        p + timedelta(days=39): "Ascension",
        p + timedelta(days=50): "Lundi de Pentecôte",
        date(annee, 7, 14): "Fête nationale",
        date(annee, 8, 15): "Assomption",
        date(annee, 11, 1): "Toussaint",
        date(annee, 11, 11): "Armistice",
        date(annee, 12, 25): "Noël",
    }


def ferie(jour: date) -> str | None:
    """Le nom du jour férié, ou None."""
    return feries(jour.year).get(jour)


def jour_sans_sms(jour: date) -> bool:
    """Dimanche ou jour férié : rien ne part."""
    return jour.weekday() == 6 or ferie(jour) is not None
