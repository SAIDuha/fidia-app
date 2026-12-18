"""Limite les essais de mot de passe : en 15 minutes, 5 erreurs bloquent l'adresse e-mail, 20 bloquent l'adresse IP
(plus large, car plusieurs personnes peuvent partager la même connexion).

Gardé en mémoire : suffisant pour un seul serveur. À passer en base le jour où il y en a plusieurs.
"""
import time
from collections import defaultdict, deque
from threading import Lock

MAX_ERREURS = 5
MAX_ERREURS_IP = 20
FENETRE_SECONDES = 15 * 60

_erreurs: dict[str, deque] = defaultdict(deque)
_verrou = Lock()


def _nettoyer(cle: str, maintenant: float) -> deque:
    file = _erreurs[cle]
    while file and maintenant - file[0] > FENETRE_SECONDES:
        file.popleft()
    if not file:
        _erreurs.pop(cle, None)
    return file


def minutes_avant_essai(*cles: str) -> int:
    """0 si on peut essayer ; sinon le nombre de minutes à attendre."""
    maintenant = time.monotonic()
    attente = 0.0
    with _verrou:
        for cle in cles:
            file = _nettoyer(cle, maintenant)
            limite = MAX_ERREURS_IP if cle.startswith("ip:") else MAX_ERREURS
            if len(file) >= limite:
                attente = max(attente, FENETRE_SECONDES - (maintenant - file[0]))
    return int(attente // 60) + 1 if attente > 0 else 0


def depasse(cle: str, limite: int, fenetre_secondes: int) -> bool:
    """Compte un passage pour cette clé ; vrai si la limite est dépassée sur la fenêtre."""
    maintenant = time.monotonic()
    with _verrou:
        file = _erreurs[cle]
        while file and maintenant - file[0] > fenetre_secondes:
            file.popleft()
        if len(file) >= limite:
            return True
        file.append(maintenant)
        return False


def noter_erreur(*cles: str) -> None:
    maintenant = time.monotonic()
    with _verrou:
        for cle in cles:
            _erreurs[cle].append(maintenant)


def effacer(*cles: str) -> None:
    with _verrou:
        for cle in cles:
            _erreurs.pop(cle, None)
