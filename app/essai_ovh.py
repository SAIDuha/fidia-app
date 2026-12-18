"""Vérifier le branchement OVH.

python -m app.essai_ovh 06XXXXXXXX   affiche les crédits et envoie UN SMS de test (on peut y répondre)
python -m app.essai_ovh reponses     affiche les SMS reçus chez OVH (sans les effacer)
"""
import sys

from .ovh import EnvoyeurOvh, OvhPasPret, credits
from .routers.client import normaliser_mobile


def main() -> None:
    try:
        envoyeur = EnvoyeurOvh()
    except OvhPasPret as exc:
        print("Pas prêt :", exc)
        return
    print("Compte SMS :", envoyeur.compte)
    print("Crédits restants :", credits(envoyeur.client))
    if len(sys.argv) < 2:
        print("Pour envoyer un SMS de test : python -m app.essai_ovh 06XXXXXXXX")
        return
    if sys.argv[1] == "reponses":
        ids = envoyeur.client.get(f"/sms/{envoyeur.compte}/incoming")
        if not ids:
            print("Aucune réponse reçue pour l'instant (ça peut prendre une minute).")
        for ident in ids:
            recu = envoyeur.client.get(f"/sms/{envoyeur.compte}/incoming/{ident}")
            print(f"Reçu de {recu.get('sender')} le {recu.get('creationDatetime')} : {recu.get('message')}")
        return
    numero = normaliser_mobile(sys.argv[1])
    if not numero:
        print("Ce n'est pas un portable français :", sys.argv[1])
        return
    ok, erreur = envoyeur.envoyer(numero, "Fidia : ceci est un SMS de test. Répondez OUI pour tester la réponse.",
                                  "court", "Fidia")
    print("Envoyé !" if ok else f"Refusé : {erreur}")


if __name__ == "__main__":
    main()
