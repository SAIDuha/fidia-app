"""Les e-mails de Fidia : le même design pour tous (fond crème, carte blanche, bouton noir).

Chaque e-mail part en deux versions dans le même message : HTML (le joli) et texte brut
(pour les messageries qui n'affichent pas le HTML, et pour l'anti-spam).

Les déclencheurs automatiques (bilan du lundi, réponses de clients, SMS presque finis,
affiche pas encore scannée) sont dans `tournee_mails`, appelée par la tournée régulière.
"""
from __future__ import annotations

import html
import logging
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import courriel
from .config import SMS_QUOTA_MOIS, URL_PUBLIQUE
from .models import Client, Commerce, Reponse, maintenant

journal = logging.getLogger("fidia.courriel")

TITRE = "'Space Grotesk',Helvetica,Arial,sans-serif"
TEXTE = "Inter,Helvetica,Arial,sans-serif"
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def url(chemin: str = "") -> str:
    return (URL_PUBLIQUE or "https://fidiapro.fr").rstrip("/") + chemin


def e(texte) -> str:
    return html.escape(str(texte), quote=True)


# ---------- Les briques du design ----------

def orange(texte: str) -> str:
    return f'<span style="color:#E5482B">{e(texte)}</span>'


def para(contenu: str, couleur: str = "#4A4D52", taille: int = 16, marge: str = "0 0 20px") -> str:
    return f'<p style="margin:{marge};font:400 {taille}px/1.55 {TEXTE};color:{couleur}">{contenu}</p>'


def gras(texte: str) -> str:
    return f'<b style="color:#14161A">{e(texte)}</b>'


def bouton(texte: str, lien: str, couleur: str = "#14161A") -> str:
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin-top:8px"><tr>'
            f'<td style="background:{couleur};border-radius:999px"><a href="{e(lien)}" style="display:inline-block;'
            f'padding:15px 28px;font:600 16px {TEXTE};color:#FFFFFF;text-decoration:none">{e(texte)}</a></td></tr></table>')


def note(texte: str) -> str:
    return (f'<p style="margin:28px 0 0;padding-top:20px;border-top:1px solid #EFEBE3;'
            f'font:400 13px/1.5 {TEXTE};color:#8A8D93">{texte}</p>')


def chiffres(items: list[tuple[str, str, str]]) -> str:
    cases = "".join(
        f'<td width="{100 // len(items)}%" style="padding:0 6px" valign="top"><div style="background:#F6F4EF;'
        f'border-radius:16px;padding:16px 14px"><div style="font:700 28px/1 {TITRE};letter-spacing:-1px;color:{c}">'
        f'{e(v)}</div><div style="margin-top:6px;font:500 13px/1.3 {TEXTE};color:#4A4D52">{e(l)}</div></div></td>'
        for v, l, c in items)
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:4px 0 24px"><tr>{cases}</tr></table>'


def etapes(items: list[tuple[str, str]]) -> str:
    sortie = ""
    for i, (titre, detail) in enumerate(items, 1):
        fond = "#E5482B" if i == len(items) else "#0F766E"
        sortie += (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:12px"><tr>'
                   f'<td width="34" valign="top"><div style="width:26px;height:26px;border-radius:50%;background:{fond};'
                   f'color:#FFFFFF;font:700 13px/26px {TEXTE};text-align:center">{i}</div></td>'
                   f'<td style="font:400 15px/1.5 {TEXTE};color:#4A4D52">{gras(titre)}<br>{e(detail)}</td></tr></table>')
    return sortie


def bulle(qui: str, texte: str, quand: str) -> str:
    return (f'<div style="background:#F6F4EF;border-radius:16px;padding:16px 18px;margin:0 0 12px">'
            f'<div style="font:600 13px {TEXTE};color:#14161A">{e(qui)} <span style="font-weight:400;color:#8A8D93">'
            f'· {e(quand)}</span></div><div style="margin-top:8px;display:inline-block;background:#E9E6DF;'
            f'border-radius:16px 16px 16px 4px;padding:10px 14px;font:400 15px/1.45 {TEXTE};color:#14161A">{e(texte)}</div></div>')


def jauge(pourcent: int) -> str:
    pourcent = max(0, min(100, pourcent))
    return (f'<div style="background:#EFEBE3;border-radius:99px;height:10px;margin:0 0 8px">'
            f'<div style="width:{pourcent}%;background:#E5482B;height:10px;border-radius:99px"></div></div>')


def page(sujet: str, etiquette: str, titre: str, corps: str) -> str:
    """La page complète : logo, carte blanche, pied de page. `titre` peut contenir du HTML (orange)."""
    return f'''<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{e(sujet)}</title></head><body style="margin:0;padding:0;background:#F6F4EF">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F6F4EF"><tr><td align="center" style="padding:32px 16px 36px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px">
<tr><td style="padding:0 8px 22px"><a href="{url()}" style="text-decoration:none"><img src="{url('/assets/img/logo-mail.png')}" width="34" height="34" alt="" style="vertical-align:middle;border:0">
<span style="vertical-align:middle;font:700 26px/1 {TITRE};letter-spacing:-1px;color:#14161A">fid<span style="color:#E5482B">ia</span></span></a></td></tr>
<tr><td style="background:#FFFFFF;border-radius:22px;padding:38px 34px">
<p style="margin:0 0 10px;font:700 12px {TEXTE};letter-spacing:1.5px;text-transform:uppercase;color:#0F766E">{e(etiquette)}</p>
<h1 style="margin:0 0 16px;font:700 30px/1.1 {TITRE};letter-spacing:-1px;color:#14161A">{titre}</h1>
{corps}
</td></tr>
<tr><td align="center" style="padding:22px 8px;font:400 12px/1.6 {TEXTE};color:#8A8D93">Fidia · fait revenir vos clients au bon moment<br>
<a href="{url()}" style="color:#8A8D93">fidiapro.fr</a> · contact@fidiapro.fr</td></tr>
</table></td></tr></table></body></html>'''


def envoyer(destinataire: str, sujet: str, texte: str, html_: str) -> bool:
    """Envoie sans jamais faire planter l'appelant. Renvoie True si c'est parti."""
    try:
        courriel.envoyer(destinataire, sujet, texte, html_)
        return True
    except Exception:
        journal.exception("Envoi de l'e-mail « %s » impossible", sujet)
        return False


# ---------- 1. Bienvenue ----------

def bienvenue(commerce: Commerce) -> bool:
    sujet = f"Bienvenue sur Fidia, {commerce.nom}"
    lien = url("/espace.html")
    corps = (para("Votre espace est prêt. 3 petites choses et vos clients reviennent tout seuls :")
             + etapes([("Posez votre affiche", "Imprimez-la et posez-la au comptoir. Vos clients la scannent en payant."),
                       ("Ajoutez vos clients", "Prénom et téléphone suffisent. Ils reçoivent un petit mot de bienvenue."),
                       ("Laissez faire Fidia", "Chaque client reçoit un SMS au bon moment pour revenir.")])
             + bouton("Ouvrir mon espace", lien)
             + note("Une question ? Répondez simplement à ce mail, on vous lit."))
    texte = (f"Bienvenue sur Fidia, {commerce.nom} !\n\nVotre espace est prêt. 3 petites choses :\n"
             "1. Posez votre affiche au comptoir.\n2. Ajoutez vos clients (prénom et téléphone).\n"
             f"3. Laissez faire Fidia : chaque client reçoit un SMS au bon moment.\n\nVotre espace : {lien}\n\n"
             "Une question ? Répondez simplement à ce mail.\n\nFidia")
    return envoyer(commerce.email, sujet, texte,
                   page(sujet, commerce.nom, f"Bienvenue sur Fidia, {orange(commerce.nom + '.')}", corps))


# ---------- 1 bis. Le code de confirmation de l'e-mail ----------

def code_confirmation(destinataire: str, nom: str, code: str) -> bool:
    sujet = f"{code} est votre code Fidia"
    gros = (f'<div style="margin:6px 0 26px;background:#F6F4EF;border-radius:18px;padding:22px 10px;text-align:center;'
            f'font:700 40px/1 {TITRE};letter-spacing:10px;color:#14161A">{e(code)}</div>')
    corps = (para(f"Recopiez ce code pour confirmer l'adresse e-mail de {gras(nom)} et ouvrir votre espace.", marge="0 0 18px")
             + gros
             + para("Il marche pendant 15 minutes.", "#8A8D93", 14, "0")
             + note("Vous n'avez pas créé de compte Fidia ? Ignorez simplement ce mail : sans ce code, rien n'est activé."))
    texte = (f"Votre code Fidia : {code}\n\nRecopiez-le pour confirmer votre adresse e-mail et ouvrir votre espace {nom}. "
             "Il marche pendant 15 minutes.\n\nVous n'avez pas créé de compte Fidia ? Ignorez ce mail.\n\nFidia")
    return envoyer(destinataire, sujet, texte,
                   page(sujet, nom, f"Votre code {orange('de confirmation.')}", corps))


# ---------- 1 ter. Métier pas dans la liste : la demande est bien reçue ----------

MOMENTS_TEXTE = {"matin": "le matin", "apres-midi": "l'après-midi", "soir": "le soir"}


def demande_recue(destinataire: str, metier: str, moment: str) -> bool:
    """Au visiteur qui a laissé son e-mail : on le recontacte sous 48 h."""
    sujet = "Bien reçu : on vous contacte sous 48 h"
    quand = MOMENTS_TEXTE.get(moment, "")
    recap = (f'<div style="margin:4px 0 24px;background:#F6F4EF;border-radius:16px;padding:16px 18px;'
             f'font:400 15px/1.6 {TEXTE};color:#4A4D52">Votre métier : {gras(metier)}'
             + (f"<br>On vous appelle de préférence : {gras(quand)}" if quand else "") + "</div>")
    corps = (para("Merci ! Votre demande est bien arrivée. Quelqu'un de l'équipe Fidia vous contacte "
                  f"{gras('sous 48 h')} pour préparer votre espace avec vous.")
             + recap
             + para("Pendant l'échange, on parle de vos clients, de leur rythme et de vos prestations. "
                    "Ensuite, on prépare vos messages et votre affiche QR.", marge="0")
             + note("Une question d'ici là ? Répondez simplement à ce mail, on vous lit."))
    texte = (f"Bien reçu !\n\nVotre demande est arrivée. Quelqu'un de l'équipe Fidia vous contacte sous 48 h "
             f"pour préparer votre espace.\n\nVotre métier : {metier}\n"
             + (f"On vous appelle de préférence : {quand}\n" if quand else "")
             + "\nUne question d'ici là ? Répondez simplement à ce mail.\n\nFidia")
    return envoyer(destinataire, sujet, texte,
                   page(sujet, "Espace sur mesure", f"On s'occupe {orange('de tout.')}", corps))


def nouvelle_demande_equipe(destinataire: str, numero: int, metier: str, contact: str, moment: str) -> bool:
    """À l'équipe Fidia (contact@fidiapro.fr) : une nouvelle demande à rappeler sous 48 h."""
    quand = MOMENTS_TEXTE.get(moment, "n'importe quand")
    sujet = f"Nouvelle demande n°{numero} : {metier}"
    corps = (para(f"Quelqu'un attend votre appel {gras('sous 48 h')}.")
             + f'<div style="margin:4px 0 0;background:#F6F4EF;border-radius:16px;padding:16px 18px;'
               f'font:400 15px/1.7 {TEXTE};color:#4A4D52">Métier : {gras(metier)}<br>Contact : {gras(contact)}'
               f'<br>Plutôt : {gras(quand)}</div>')
    texte = f"Nouvelle demande n°{numero}\n\nMétier : {metier}\nContact : {contact}\nPlutôt : {quand}\n\nÀ rappeler sous 48 h."
    return envoyer(destinataire, sujet, texte, page(sujet, f"Demande n°{numero}", f"Un nouveau {orange('métier.')}", corps))


# ---------- 2. Mot de passe oublié ----------

def mot_de_passe_oublie(destinataire: str, nom: str, lien: str) -> bool:
    sujet = "Votre nouveau mot de passe Fidia"
    corps = (para(f"Vous avez demandé à changer le mot de passe de {gras(nom)}. "
                  "Le bouton ci-dessous marche une seule fois, pendant 1 heure.", marge="0 0 28px")
             + bouton("Choisir mon mot de passe", lien)
             + note("Ce n'est pas vous ? Ignorez simplement ce mail : votre mot de passe ne change pas."))
    texte = (f"Bonjour,\n\nVous avez demandé un nouveau mot de passe pour {nom} sur Fidia.\n\n"
             f"Choisissez-le ici (lien valable 1 heure, une seule fois) :\n{lien}\n\n"
             "Si ce n'est pas vous, ignorez simplement cet e-mail : votre mot de passe ne change pas.\n\nFidia")
    return envoyer(destinataire, sujet, texte,
                   page(sujet, nom, f"Choisissez votre {orange('nouveau mot de passe.')}", corps))


# ---------- 3. Mot de passe changé ----------

def mot_de_passe_change(commerce: Commerce, moment: datetime) -> bool:
    from .sms import heure_paris
    ici = heure_paris(moment)
    quand = f"le {ici.day} {MOIS[ici.month - 1]} à {ici.hour} h {ici.minute:02d}"
    sujet = "Votre mot de passe Fidia a été changé"
    lien = url("/connexion?oubli=1")
    corps = (para(f"Le mot de passe de votre espace {gras(commerce.nom)} a été changé {e(quand)}.")
             + para("C'était bien vous ? Alors tout va bien, vous n'avez rien à faire.", marge="0 0 28px")
             + bouton("Ce n'est pas moi", lien, "#E5482B")
             + note("Si vous n'avez rien changé, cliquez sur le bouton et choisissez tout de suite un nouveau mot de passe."))
    texte = (f"Bonjour,\n\nLe mot de passe de votre espace {commerce.nom} a été changé {quand}.\n\n"
             "C'était bien vous ? Vous n'avez rien à faire.\n\n"
             f"Ce n'est pas vous ? Choisissez tout de suite un nouveau mot de passe : {lien}\n\nFidia")
    return envoyer(commerce.email, sujet, texte,
                   page(sujet, "Sécurité", f"Votre mot de passe {orange('a été changé.')}", corps))


# ---------- 4. Bilan de la semaine (seulement si elle a été bonne) ----------

BILAN_MINIMUM = 1  # au moins 1 client revenu grâce à Fidia, sinon pas de mail


def bilan_semaine(commerce: Commerce, db: Session, moment: datetime) -> bool | None:
    """Le bilan de la semaine passée. None = pas envoyé, la semaine n'était pas assez bonne."""
    from .comptoir import tableau
    from .sms import PARIS, heure_paris, prevus_par_jour

    aujourd_hui = heure_paris(moment).date()
    lundi = aujourd_hui - timedelta(days=aujourd_hui.weekday())
    dimanche_passe = lundi - timedelta(days=1)
    fin_semaine = datetime.combine(dimanche_passe, time(23, 0), PARIS)
    t = tableau(commerce, db, "semaine", fin_semaine)
    if t["revenus"] < BILAN_MINIMUM:
        return None

    debut = dimanche_passe - timedelta(days=6)
    du = f"{debut.day} {MOIS[debut.month - 1]}" if debut.month != dimanche_passe.month else str(debut.day)
    samedi = dimanche_passe - timedelta(days=1)
    periode = f"Semaine du {du} au {samedi.day} {MOIS[samedi.month - 1]}"

    prevus = prevus_par_jour(commerce, db, moment)
    a_venir = [x for jour, liste in prevus.items() if lundi <= jour < lundi + timedelta(days=7)
               for x in liste if x.get("sorte", "relance") == "relance"]
    prenoms = []
    for x in a_venir:
        if x["prenom"] not in prenoms:
            prenoms.append(x["prenom"])
    n = t["revenus"]
    revenus = f"{n} client{'s' if n > 1 else ''}"
    sujet = f"Votre semaine Fidia : {revenus} revenu{'s' if n > 1 else ''}"

    lignes_html, lignes_texte = [], []
    if a_venir:
        noms = ", ".join(prenoms[:3]) + (f" et {len(prenoms) - 3} autre{'s' if len(prenoms) > 4 else ''}" if len(prenoms) > 3 else "")
        lignes_html.append(para(f"{gras('Cette semaine')}, Fidia écrira à {len(prenoms)} client{'s' if len(prenoms) > 1 else ''} : {e(noms)}.", taille=15))
        lignes_texte.append(f"Cette semaine, Fidia écrira à {len(prenoms)} client(s) : {noms}.")
    attente = t["a_traiter"]["total"]
    if attente:
        lignes_html.append(para(f"{gras('À traiter :')} {attente} réponse{'s' if attente > 1 else ''} de client{'s' if attente > 1 else ''} "
                                f"{'attendent' if attente > 1 else 'attend'} dans vos messages.", taille=15))
        lignes_texte.append(f"À traiter : {attente} réponse(s) de clients dans vos messages.")

    lien = url("/espace.html")
    corps = (chiffres([(str(n), f"client{'s' if n > 1 else ''} revenu{'s' if n > 1 else ''}", "#0F766E"),
                       (f"{t['gain']} €", "ramenés", "#E5482B"),
                       (str(t["relances"]), "SMS de relance", "#14161A")])
             + "".join(lignes_html)
             + bouton("Voir le détail", lien)
             + note("Vous recevez ce bilan le lundi, quand votre semaine a été bonne. "
                    "Vous pouvez l'arrêter dans Mon commerce."))
    texte = (f"{periode}\n\nCette semaine, {revenus} {'sont revenus' if n > 1 else 'est revenu'} grâce à Fidia, "
             f"soit {t['gain']} € ramenés, pour {t['relances']} SMS de relance.\n\n"
             + "\n".join(lignes_texte) + f"\n\nLe détail : {lien}\n\nFidia")
    titre = f"La semaine dernière, {orange(revenus)} {'sont revenus' if n > 1 else 'est revenu'}."
    return envoyer(commerce.email, sujet, texte, page(sujet, periode, titre, corps))


# ---------- 5. Des clients ont répondu (regroupés, au plus un mail toutes les 2 heures) ----------

ECART_REPONSES = timedelta(hours=2)


def reponses_clients(commerce: Commerce, reponses: list[Reponse], prenoms: dict[int, str]) -> bool:
    from .sms import heure_paris
    from .routers.clientes import telephone_lisible

    def qui(r: Reponse) -> str:
        return prenoms.get(r.client_id) or telephone_lisible(r.telephone)

    if len(reponses) == 1:
        nom = qui(reponses[0])
        faits = {"noté": "a pris rendez-vous", "déplacé": "a déplacé son rendez-vous", "annulé": "a annulé son rendez-vous"}
        fait = next((v for k, v in faits.items() if (reponses[0].issue or "").startswith("Rendez-vous " + k)), None)
        sujet = f"{nom} {fait}" if fait else f"{nom} a répondu à votre SMS"
        titre = f"{e(nom)} {orange(fait + '.')}" if fait else f"{e(nom)} vous {orange('a répondu.')}"
    else:
        sujet = f"{len(reponses)} clients ont répondu à vos SMS"
        titre = f"{len(reponses)} clients vous {orange('ont répondu.')}"
    bulles, lignes = "", []
    for r in reponses[:5]:
        ici = heure_paris(r.recue_le)
        quand = f"{ici.day} {MOIS[ici.month - 1]} à {ici.hour} h {ici.minute:02d}"
        bulles += bulle(f"{qui(r)} · {telephone_lisible(r.telephone)}", r.texte, quand)
        if r.issue:
            bulles += para(e(r.issue), taille=14, marge="0 0 14px")
        lignes.append(f"- {qui(r)} ({telephone_lisible(r.telephone)}), {quand} : {r.texte}" + (f" ({r.issue})" if r.issue else ""))
    if len(reponses) > 5:
        bulles += para(f"Et {len(reponses) - 5} autre{'s' if len(reponses) > 6 else ''} dans vos messages.", taille=14)
    lien = url("/espace.html#messages")
    corps = (para("Réponses à vos SMS Fidia :", marge="0 0 14px") + bulles
             + (para("Rappelez-les ou répondez depuis votre téléphone.", marge="12px 0 26px")
                if any(r.traitee_le is None for r in reponses) else para("Vous n'avez rien à faire.", marge="12px 0 26px"))
             + bouton("Voir mes messages", lien)
             + note("Fidia ne note que les heures libres de votre agenda." if commerce.agenda_actif
                    else "Fidia ne répond jamais à votre place : c'est vous qui choisissez."))
    texte = "Réponses à vos SMS Fidia :\n\n" + "\n".join(lignes) + f"\n\nVos messages : {lien}\n\nFidia"
    return envoyer(commerce.email, sujet, texte, page(sujet, "Messages", titre, corps))


# ---------- 6. Plus beaucoup de SMS ----------

SEUIL_SMS = 0.9


def sms_presque_finis(commerce: Commerce, utilises: int, quota: int, aujourd_hui: date) -> bool:
    reste = max(0, quota - utilises)
    sujet = f"Plus que {reste} SMS ce mois-ci"
    mois_suivant = MOIS[aujourd_hui.month % 12]
    lien = url("/espace.html#messages")
    corps = (jauge(round(100 * utilises / quota) if quota else 100)
             + para(f"{utilises} SMS envoyés sur {quota} · le compteur repart le 1er {mois_suivant}.", "#8A8D93", 13, "0 0 22px")
             + para("Quand il n'en reste plus, Fidia met les relances en pause jusqu'au mois suivant : "
                    "aucun SMS ne part en plus, rien ne vous est facturé.", marge="0 0 28px")
             + bouton("Voir mes SMS", lien)
             + note("Besoin de plus de SMS ce mois-ci ? Répondez simplement à ce mail."))
    texte = (f"Il vous reste {reste} SMS ce mois-ci : {utilises} SMS envoyés sur {quota}. "
             f"Le compteur repart le 1er {mois_suivant}.\n\nQuand il n'en reste plus, Fidia met les relances en pause "
             f"jusqu'au mois suivant.\n\nVos SMS : {lien}\n\nBesoin de plus ? Répondez à ce mail.\n\nFidia")
    return envoyer(commerce.email, sujet, texte,
                   page(sujet, "Vos SMS", f"Il vous reste {orange(f'{reste} SMS')} ce mois-ci.", corps))


# ---------- 7. L'affiche pas encore scannée ----------

JOURS_AFFICHE = 3


def affiche_pas_scannee(commerce: Commerce) -> bool:
    sujet = "Votre affiche Fidia vous attend"
    lien = url("/espace.html#affiche")
    corps = (para(f"Votre espace est prêt depuis {JOURS_AFFICHE} jours, mais personne n'a encore scanné votre affiche.")
             + para("C'est elle qui fait tout démarrer : posée près de la caisse, vos clients la scannent en payant, "
                    "sans rien installer.", marge="0 0 28px")
             + bouton("Télécharger mon affiche", lien)
             + note("Déjà posée ? Parfait, les premiers scans arrivent vite."))
    texte = (f"Votre espace Fidia est prêt depuis {JOURS_AFFICHE} jours, mais personne n'a encore scanné votre affiche.\n\n"
             "Posée près de la caisse, vos clients la scannent en payant, sans rien installer.\n\n"
             f"Votre affiche : {lien}\n\nFidia")
    return envoyer(commerce.email, sujet, texte,
                   page(sujet, commerce.nom, f"Votre affiche vous {orange('attend.')}", corps))


# ---------- Les envois automatiques, à chaque tournée ----------

HEURE_BILAN = 8


def tournee_mails(db: Session, moment: datetime | None = None, commerce_id: int | None = None) -> dict:
    """Regarde, pour chaque commerce, s'il y a un e-mail automatique à envoyer. Ne renvoie jamais deux fois le même."""
    from .sms import heure_paris, sms_du_mois

    moment = moment or maintenant()
    ici = heure_paris(moment)
    aujourd_hui = ici.date()
    lundi = aujourd_hui - timedelta(days=aujourd_hui.weekday())
    mois = aujourd_hui.strftime("%Y-%m")
    compte = {"bilans": 0, "reponses": 0, "sms": 0, "affiches": 0}

    requete = select(Commerce) if commerce_id is None else select(Commerce).where(Commerce.id == commerce_id)
    for commerce in db.scalars(requete).all():
        try:
            # 4. Bilan : le lundi à partir de 8 h, une seule fois par semaine, et seulement si la semaine était bonne.
            if ici.weekday() == 0 and ici.hour >= HEURE_BILAN and commerce.bilan_semaine_fait != lundi.isoformat():
                commerce.bilan_semaine_fait = lundi.isoformat()
                db.commit()
                if commerce.bilan_mail and commerce.cree_le and heure_paris(commerce.cree_le).date() < lundi:
                    if bilan_semaine(commerce, db, moment):
                        compte["bilans"] += 1

            # 5. Réponses de clients pas encore signalées (pas les STOP), au plus un mail toutes les 2 heures.
            dernier = commerce.reponses_mail_le
            if dernier is None or _aware(dernier) <= moment - ECART_REPONSES:
                depuis = moment - timedelta(days=1)  # jamais de vieilles réponses (ex. : à la mise en route)
                if moment.tzinfo and db.bind.dialect.name == "sqlite":
                    depuis = depuis.replace(tzinfo=None)
                nouvelles = db.scalars(select(Reponse).where(
                    Reponse.commerce_id == commerce.id, Reponse.mail_le.is_(None),
                    or_(Reponse.traitee_le.is_(None), Reponse.issue.like("Rendez-vous%")),
                    Reponse.sorte != "stop", Reponse.recue_le >= depuis).order_by(Reponse.recue_le)).all()
                if nouvelles:
                    ids = {r.client_id for r in nouvelles if r.client_id}
                    prenoms = dict(db.execute(select(Client.id, Client.prenom).where(Client.id.in_(ids))).all()) if ids else {}
                    for r in nouvelles:
                        r.mail_le = moment
                    commerce.reponses_mail_le = moment
                    db.commit()
                    if reponses_clients(commerce, nouvelles, prenoms):
                        compte["reponses"] += 1

            # 6. SMS presque finis : une fois par mois, au-delà de 90 %.
            if commerce.alerte_sms_mois != mois and SMS_QUOTA_MOIS:
                utilises = sms_du_mois(commerce, db, moment)
                if utilises >= SEUIL_SMS * SMS_QUOTA_MOIS:
                    commerce.alerte_sms_mois = mois
                    db.commit()
                    if sms_presque_finis(commerce, utilises, SMS_QUOTA_MOIS, aujourd_hui):
                        compte["sms"] += 1

            # 7. Affiche jamais scannée 3 jours après l'inscription (une seule fois, et pas pour les vieux comptes).
            if commerce.relance_affiche_le is None and commerce.cree_le:
                age = moment - _aware(commerce.cree_le)
                if timedelta(days=JOURS_AFFICHE) <= age <= timedelta(days=JOURS_AFFICHE + 7) and 9 <= ici.hour < 19:
                    scans = db.scalar(select(func.count(Client.id)).where(
                        Client.commerce_id == commerce.id, Client.origine == "affiche")) or 0
                    commerce.relance_affiche_le = moment
                    db.commit()
                    if not scans and affiche_pas_scannee(commerce):
                        compte["affiches"] += 1
        except Exception:
            db.rollback()
            journal.exception("E-mails automatiques impossibles pour le commerce %s", commerce.id)
    return compte


def _aware(moment: datetime) -> datetime:
    from datetime import timezone
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
