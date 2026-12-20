"""Le rythme de chaque client : appris à partir de ses visites.

Dès 3 jours de visite différents, Fidia regarde l'écart entre ses visites (les 6 derniers au plus)
et prend la valeur du milieu (la médiane) : une visite exceptionnelle ne fausse pas tout.
La relance part un peu après le moment où le client revient d'habitude (+10 %, au moins 1 jour),
pour ne pas écrire à quelqu'un qui allait revenir de lui-même.
Garde-fou : le rythme appris reste entre la moitié et le double de celui de la prestation.
"""
from __future__ import annotations

import math
from datetime import date
from statistics import median

VISITES_MINIMUM = 3
ECARTS_RETENUS = 6


def rythme_appris(jours_de_visite: list[date], rythme_prestation: int) -> int | None:
    """Le rythme du client en jours, ou None s'il n'a pas encore assez de visites."""
    jours = sorted(set(jours_de_visite))
    if len(jours) < VISITES_MINIMUM:
        return None
    ecarts = [(b - a).days for a, b in zip(jours, jours[1:])][-ECARTS_RETENUS:]
    rythme = round(median(ecarts))
    if rythme_prestation:
        rythme = max(math.ceil(rythme_prestation / 2), min(rythme_prestation * 2, rythme))
    return max(1, rythme)


def delai_relance(rythme_client: int | None, rythme_prestation: int) -> int:
    """Combien de jours après la dernière visite part la relance (0 = pas de relance)."""
    if not rythme_prestation:
        return 0  # prestation sans relance : on respecte le choix du commerçant
    if rythme_client is None:
        return rythme_prestation
    return rythme_client + max(1, math.ceil(rythme_client * 0.1))
