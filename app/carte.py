"""La carte de fidélité que voit le client : titre, nombre de tampons, prestations proposées."""
from .models import Commerce, Prestation

TAMPONS_POSSIBLES = (5, 8, 10)


def nombre_tampons(commerce: Commerce) -> int:
    return commerce.carte_tampons if commerce.carte_tampons in TAMPONS_POSSIBLES else 10


def titre_carte(commerce: Commerce) -> str:
    """La phrase en gros sur la carte, tirée de la récompense choisie pour l'affiche."""
    n = nombre_tampons(commerce)
    recompense = commerce.affiche_recompense or ""
    if recompense == "dixieme":
        return f"La {n}e visite vous est offerte."
    if recompense == "moins10":
        return f"-10 % après {n} visites."
    if recompense == "perso" and (commerce.affiche_recompense_perso or "").strip():
        texte = commerce.affiche_recompense_perso.strip()
        return f"{texte} après {n} visites."
    return f"Vos visites chez {commerce.nom}."


def recompense_courte(commerce: Commerce) -> str:
    """Ce qu'on gagne, en quelques mots : « la 10e offerte », « vos -10 % »…"""
    n = nombre_tampons(commerce)
    recompense = commerce.affiche_recompense or ""
    if recompense == "dixieme":
        return f"la {n}e offerte"
    if recompense == "moins10":
        return "vos -10 %"
    if recompense == "perso":
        return (commerce.affiche_recompense_perso or "").strip()
    return ""


def recompense_case(commerce: Commerce) -> str:
    """Le mot écrit dans la dernière case de la carte, selon la récompense choisie par le commerçant."""
    recompense = commerce.affiche_recompense or ""
    if recompense == "dixieme":
        return "offert"
    if recompense == "moins10":
        return "-10 %"
    return "cadeau"


def recompense_gagnee(commerce: Commerce) -> str:
    """La phrase affichée quand la carte est pleine."""
    n = nombre_tampons(commerce)
    recompense = commerce.affiche_recompense or ""
    if recompense == "dixieme":
        return f"Votre {n}e visite est offerte."
    if recompense == "moins10":
        return "-10 % sur cette visite."
    texte = (commerce.affiche_recompense_perso or "").strip()
    return f"{texte}." if texte and not texte.endswith((".", "!")) else texte


# Sans 0, O, 1, I, L : un code qu'on lit sans se tromper au comptoir.
_ALPHABET_CODE = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def nouveau_code_recompense() -> str:
    import secrets
    return "".join(secrets.choice(_ALPHABET_CODE) for _ in range(4))


def a_une_recompense(commerce: Commerce) -> bool:
    recompense = commerce.affiche_recompense or ""
    return recompense in ("dixieme", "moins10") or (recompense == "perso" and bool((commerce.affiche_recompense_perso or "").strip()))


def ids_proposes(commerce: Commerce) -> list[int] | None:
    """Les prestations que le commerçant a choisi de montrer ; None = toutes."""
    brut = (commerce.page_prestations or "").strip()
    if not brut:
        return None
    return [int(x) for x in brut.split(",") if x.strip().isdigit()]


def prestations_proposees(commerce: Commerce) -> list[Prestation]:
    choix = ids_proposes(commerce)
    if choix is None:
        return list(commerce.prestations)
    return [p for p in commerce.prestations if p.id in set(choix)]


def tampons_sur_carte(total_visites: int, n: int) -> int:
    """Tampons sur la carte en cours. Une carte pleine reste affichée pleine jusqu'à la visite suivante."""
    if total_visites <= 0:
        return 0
    return (total_visites - 1) % n + 1
