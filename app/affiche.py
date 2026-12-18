"""Les phrases d'accroche et les récompenses proposées sur l'affiche QR.

Une seule source : le serveur les envoie à l'interface, et les utilise pour l'affiche.
"""

COULEURS = ("ink", "cream", "teal", "coral")

# code : (début, fin mise en couleur)
PHRASES: dict[str, tuple[str, str]] = {
    "creneau": ("Un créneau se libère ?", "Recevez-le avant tout le monde."),
    "fidelite": ("Scannez à chaque visite :", "votre fidélité est récompensée."),
    "rappel": ("Plus besoin d'y penser :", "on vous rappelle au bon moment."),
    "offres": ("Les offres réservées à nos habitués,", "directement par SMS."),
}

# code : (gros texte, détail, libellé du bouton)
RECOMPENSES: dict[str, tuple[str, str, str]] = {
    "moins10": ("-10 %", "sur votre prochaine visite", "-10 %"),
    "dixieme": ("10e", "visite offerte", "10e visite offerte"),
}
