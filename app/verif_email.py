"""Vérifier une adresse e-mail à l'inscription, avant d'envoyer le code de confirmation.

1. Elle est bien écrite (un @, un point, pas d'espace…).
2. Fautes de frappe sur les boîtes connues : « gmial.com » -> on propose « gmail.com ».
   Une adresse pro (contact@salon-nour.fr) ne ressemble à aucune boîte connue : rien n'est proposé.
3. Les adresses jetables (yopmail…) sont refusées.
4. Le domaine sait recevoir des e-mails (enregistrement MX dans le DNS). Si le DNS ne répond pas,
   on laisse passer : le code de confirmation reste la vraie preuve.
"""
from __future__ import annotations

import re

from . import config

FORME = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")

CONNUS = [
    "gmail.com", "hotmail.fr", "hotmail.com", "outlook.fr", "outlook.com", "live.fr", "live.com", "msn.com",
    "yahoo.fr", "yahoo.com", "icloud.com", "me.com", "orange.fr", "wanadoo.fr", "free.fr", "sfr.fr", "neuf.fr",
    "laposte.net", "bbox.fr", "aol.com", "gmx.fr", "protonmail.com", "proton.me",
]

JETABLES = {
    "yopmail.com", "yopmail.fr", "yopmail.net", "10minutemail.com", "10minutemail.net", "guerrillamail.com",
    "guerrillamail.net", "sharklasers.com", "mailinator.com", "tempmail.com", "temp-mail.org", "temp-mail.io",
    "throwawaymail.com", "trashmail.com", "trashmail.fr", "getnada.com", "nada.email", "maildrop.cc",
    "dispostable.com", "fakeinbox.com", "mailnesia.com", "mintemail.com", "mohmal.com", "emailondeck.com",
    "jetable.org", "spambox.us", "tempinbox.com", "moakt.com", "mail-temp.com", "tmail.ws", "tmpmail.org",
    "minuteinbox.com", "burnermail.io", "cool.fr.nf", "courriel.fr.nf", "jourrapide.com", "speed.1s.fr",
}


def distance(a: str, b: str) -> int:
    """Nombre de lettres à changer, ajouter, enlever ou inverser pour passer de a à b."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cout = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cout)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[len(a)][len(b)]


def suggestion(email: str) -> str | None:
    """Une correction probable pour une faute de frappe sur une boîte connue, sinon None."""
    local, _, domaine = email.rpartition("@")
    if not local or domaine in CONNUS:
        return None
    meilleur, ecart = None, 99
    for connu in CONNUS:
        d = distance(domaine, connu)
        if d < ecart:
            meilleur, ecart = connu, d
    # 1 faute (ou 2 sur un nom long) : c'est sûrement une faute de frappe.
    if meilleur and (ecart == 1 or (ecart == 2 and len(domaine) >= 8)):
        return f"{local}@{meilleur}"
    # « gmail.fr », « hotmail.con » : le bon nom avec la mauvaise fin.
    nom = domaine.split(".")[0]
    for connu in CONNUS:
        if connu.split(".")[0] == nom and connu != domaine:
            return f"{local}@{connu}"
    return None


def domaine_recoit(domaine: str) -> bool | None:
    """True si le domaine a une boîte mail, False s'il n'existe pas ou n'en a pas, None si on ne sait pas."""
    try:
        import dns.exception
        import dns.resolver
    except ImportError:
        return None
    try:
        reponses = dns.resolver.resolve(domaine, "MX", lifetime=3)
        return any(str(r.exchange).strip(".") for r in reponses)
    except dns.resolver.NXDOMAIN:
        return False
    except dns.resolver.NoAnswer:
        # Pas de MX : la norme autorise un serveur directement sur le domaine.
        try:
            dns.resolver.resolve(domaine, "A", lifetime=3)
            return True
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return False
        except dns.exception.DNSException:
            return None
    except dns.exception.DNSException:
        return None


def verifier(email: str) -> tuple[str | None, str | None]:
    """(erreur, suggestion). Une erreur bloque ; une suggestion est seulement proposée."""
    email = (email or "").strip().lower()
    if not FORME.match(email) or ".." in email:
        return "Cette adresse ne ressemble pas à un e-mail. Vérifiez-la.", None
    domaine = email.rpartition("@")[2]
    if domaine in JETABLES:
        return "Les adresses e-mail temporaires ne sont pas acceptées. Utilisez votre adresse habituelle.", None
    propose = suggestion(email)
    if config.VERIFIER_DNS_EMAIL and domaine not in CONNUS:
        if domaine_recoit(domaine) is False:
            return "Cette adresse ne peut pas recevoir d'e-mails. Vérifiez-la.", propose
    return None, propose
