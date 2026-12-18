"""Les métiers visés par Fidia, et les prestations proposées par défaut à l'inscription.

Le commerçant peut tout modifier ensuite. Prix en euros, rythme en jours.
"""

METIERS: dict[str, str] = {
    "onglerie": "Onglerie",
    "barbier": "Barbier",
    "coiffure": "Salon de coiffure",
    "institut": "Institut de beauté",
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
