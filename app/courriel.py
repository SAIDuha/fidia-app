"""Envoyer un e-mail (texte, et HTML en plus si fourni). Les modèles sont dans mails.py."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from . import config

journal = logging.getLogger("fidia.courriel")
ENVOYES: list[EmailMessage] = []  # les derniers e-mails « envoyés » sans SMTP (local et tests)


def envoyer(destinataire: str, sujet: str, texte: str, html: str | None = None,
            piece: tuple[str, bytes] | None = None) -> None:
    message = EmailMessage()
    message["From"] = config.SMTP_EXPEDITEUR
    message["To"] = destinataire
    message["Subject"] = sujet
    message.set_content(texte)
    if html:
        message.add_alternative(html, subtype="html")
    if piece:
        message.add_attachment(piece[1], maintype="application", subtype="octet-stream", filename=piece[0])
    if not config.SMTP_HOTE:
        journal.warning("E-mail non envoyé (pas de SMTP_HOTE) à %s : %s\n%s", destinataire, sujet, texte)
        ENVOYES.append(message)
        del ENVOYES[:-5000]
        return
    contexte = ssl.create_default_context()
    if config.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(config.SMTP_HOTE, config.SMTP_PORT, context=contexte, timeout=20) as smtp:
            smtp.login(config.SMTP_UTILISATEUR, config.SMTP_MOT_DE_PASSE)
            smtp.send_message(message)
    else:
        with smtplib.SMTP(config.SMTP_HOTE, config.SMTP_PORT, timeout=20) as smtp:
            smtp.starttls(context=contexte)
            smtp.login(config.SMTP_UTILISATEUR, config.SMTP_MOT_DE_PASSE)
            smtp.send_message(message)
