"""Les métiers visés par Fidia, et les prestations proposées par défaut à l'inscription.

Le commerçant peut tout modifier ensuite. Prix en euros, rythme en jours.
"""

METIERS: dict[str, str] = {
    "onglerie": "Onglerie",
    "barbier": "Barbier",
    "coiffure": "Salon de coiffure",
    "institut": "Institut de beauté",
    "maquillage": "Dermopigmentation",
    "toiletteur": "Toiletteur",
    "garage": "Garage",
    "sport": "Salle de sport / coach",
    "tatoueur": "Tatoueur",
    "opticien": "Opticien",
    "autre": "Autre",
}

# (catégorie, nom, prix en euros, rythme en jours ; 0 = pas de SMS)
PRESTATIONS_PAR_DEFAUT: dict[str, list[tuple[str, str, int, int]]] = {
    "onglerie": [
        ("Remplissages", "Remplissage gel", 45, 21),
        ("Remplissages", "Remplissage résine", 50, 21),
        ("Poses", "Pose complète gel", 60, 28),
        ("Semi-permanent", "Semi-permanent mains", 30, 21),
        ("Semi-permanent", "Semi-permanent pieds", 35, 28),
        ("Soins", "Beauté des pieds", 40, 60),
        ("Déposes et extras", "Dépose", 15, 0),
        ("Déposes et extras", "Nail art", 10, 0),
    ],
    "barbier": [
        ("Coupes", "Coupe", 25, 28),
        ("Coupes", "Coupe enfant", 18, 42),
        ("Barbe", "Coupe + barbe", 35, 28),
        ("Barbe", "Barbe", 15, 14),
    ],
    "coiffure": [
        ("Coupes", "Coupe femme", 40, 42),
        ("Coupes", "Coupe homme", 25, 28),
        ("Couleurs", "Couleur", 65, 42),
        ("Couleurs", "Mèches", 85, 60),
        ("Coiffage", "Brushing", 25, 14),
    ],
    "institut": [
        ("Visage", "Soin du visage", 55, 42),
        ("Épilations", "Épilation jambes", 30, 28),
        ("Épilations", "Sourcils", 15, 21),
        ("Corps", "Massage", 60, 42),
    ],
    "maquillage": [
        ("Visage", "Maquillage sourcils", 300, 365),
        ("Visage", "Maquillage lèvres", 300, 365),
        ("Visage", "Eye-liner", 250, 365),
        ("Cuir chevelu", "Tricopigmentation", 500, 365),
        ("Réparatrice", "Camouflage de cicatrices", 300, 365),
        ("Suivi", "Retouche", 100, 365),
    ],
    "toiletteur": [
        ("Toilettage", "Toilettage complet", 50, 56),
        ("Toilettage", "Bain", 30, 28),
        ("Extras", "Coupe des griffes", 10, 0),
    ],
    "garage": [
        ("Entretien", "Révision", 180, 365),
        ("Entretien", "Vidange", 90, 365),
        ("Pneus", "Changement de pneus", 60, 180),
        ("Réparations", "Réparation", 0, 0),
    ],
    "sport": [
        ("Coaching", "Séance de coaching", 40, 7),
        ("Abonnements", "Abonnement mensuel", 35, 30),
    ],
    "tatoueur": [
        ("Séances", "Séance", 150, 60),
        ("Séances", "Retouche", 50, 45),
    ],
    "opticien": [
        ("Vue", "Contrôle de la vue", 0, 730),
        ("Lentilles", "Lentilles", 40, 90),
    ],
    "autre": [],
}


# Durée habituelle, en minutes, tant que le commerçant n'a pas réglé la sienne.
DUREE_PAR_DEFAUT = 60
DUREES: dict[str, int] = {
    "remplissage gel": 90, "remplissage résine": 90, "pose complète gel": 120, "semi-permanent mains": 60,
    "semi-permanent pieds": 60, "beauté des pieds": 60, "dépose": 30, "nail art": 30,
    "coupe": 30, "coupe enfant": 30, "coupe + barbe": 45, "barbe": 15,
    "coupe femme": 60, "coupe homme": 30, "couleur": 120, "mèches": 150, "brushing": 45,
    "soin du visage": 60, "épilation jambes": 45, "sourcils": 15, "massage": 60,
    "maquillage sourcils": 150, "maquillage lèvres": 150, "eye-liner": 120, "tricopigmentation": 180, "camouflage de cicatrices": 120,
    "toilettage complet": 90, "bain": 45, "coupe des griffes": 15,
    "révision": 120, "vidange": 60, "changement de pneus": 60, "réparation": 120,
    "séance de coaching": 60, "séance": 120, "retouche": 60, "contrôle de la vue": 30, "lentilles": 30,
}


def duree_de(prestation) -> int:
    """La durée réglée par le commerçant, sinon celle du métier."""
    if prestation is None:
        return DUREE_PAR_DEFAUT
    return prestation.duree or DUREES.get((prestation.nom or "").lower(), DUREE_PAR_DEFAUT)
