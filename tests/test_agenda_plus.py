"""L'agenda, cas par cas : horaires, chevauchements, clients, sécurité entre commerces, fermetures."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.db import SessionLocal
from app.feries import feries
from app.models import Client, RendezVous

from test_agenda import prochain_jour_ouvert
from test_scenarios import code_de, nouveau_commerce, prestation, scanner

N = iter(range(1000))
PARIS = ZoneInfo("Europe/Paris")


def numero() -> str:
    return f"06985{next(N):05d}"


def rdv(salon, jour, heure, duree=60, prenom="Sarah", tel=None, **plus):
    corps = {"nouveau": {"prenom": prenom, "telephone": tel or numero()}, "jour": jour, "heure": heure, "duree": duree}
    corps.update(plus)
    return salon.post("/api/agenda", json=corps)


def regler(salon, **reglages):
    moi = salon.get("/api/moi").json()
    corps = {"nom": moi["nom"], "ville": moi["ville"], "lien_avis_google": ""}
    corps.update(reglages)
    return salon.put("/api/moi", json=corps)


def test_il_faut_etre_connecte():
    from fastapi.testclient import TestClient
    from app.main import app
    anonyme = TestClient(app)
    assert anonyme.get("/api/agenda").status_code == 401
    assert anonyme.post("/api/agenda", json={"jour": "2030-01-07", "heure": "10:00"}).status_code == 401


def test_la_semaine_est_bien_rangee():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon)
    vue = salon.get(f"/api/agenda?debut={jour.isoformat()}").json()
    lundi = date.fromisoformat(vue["lundi"])
    assert lundi.weekday() == 0 and lundi <= jour < lundi + timedelta(days=7)
    assert [j["date"] for j in vue["jours"]] == [(lundi + timedelta(days=i)).isoformat() for i in range(6)]
    assert (vue["ouverture"], vue["fermeture"], vue["places"]) == (9, 19, 1)
    assert vue["rendez_vous"] == [] and len(vue["prestations"]) > 0
    # Par défaut l'agenda est désactivé ; on peut l'activer sans toucher au reste.
    assert salon.get("/api/moi").json()["agenda_actif"] is False
    moi = regler(salon, agenda_actif=True).json()
    assert moi["agenda_actif"] is True and moi["heure_ouverture"] == 9 and moi["places"] == 1


def test_horaires_du_commerce():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon).isoformat()
    assert regler(salon, heure_ouverture=10, heure_fermeture=18).status_code == 200
    assert rdv(salon, jour, "09:30").status_code == 409                # avant l'ouverture
    trop_tard = rdv(salon, jour, "17:30")                                # finit à 18 h 30
    assert trop_tard.status_code == 409 and "10 h – 18 h" in trop_tard.json()["detail"]
    assert rdv(salon, jour, "17:00").status_code == 201                  # finit pile à 18 h
    assert rdv(salon, jour, "10:00").status_code == 201                  # commence pile à 10 h
    assert regler(salon, heure_ouverture=18, heure_fermeture=18).status_code == 422
    assert regler(salon, heure_ouverture=19, heure_fermeture=9).status_code == 422
    assert regler(salon, places=11).status_code == 422
    assert regler(salon, places=0).status_code == 422
    # Ouvert jusqu'à minuit : un rendez-vous à 23 h passe.
    assert regler(salon, heure_ouverture=10, heure_fermeture=24).status_code == 200
    assert rdv(salon, jour, "23:00").status_code == 201


def test_heures_et_durees_invalides():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon).isoformat()
    assert rdv(salon, jour, "25:00").status_code == 422
    assert rdv(salon, jour, "10:75").status_code == 422
    assert rdv(salon, jour, "10h").status_code == 422
    assert rdv(salon, jour, "10:00", duree=10).status_code == 422
    assert rdv(salon, jour, "10:00", duree=500).status_code == 422
    assert salon.post("/api/agenda", json={"jour": jour, "heure": "10:00"}).status_code == 422   # sans client
    assert rdv(salon, jour, "10:00", prestation_id=999999).status_code == 422
    assert salon.get(f"/api/agenda?debut={jour}").json()["rendez_vous"] == [], "rien n'a été créé"


def test_chevauchements():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon).isoformat()
    assert rdv(salon, jour, "09:00", prenom="Sarah").status_code == 201         # 9 h – 10 h
    pris = rdv(salon, jour, "09:45", duree=30)
    assert pris.status_code == 409 and "Sarah (9 h – 10 h)" in pris.json()["detail"]
    assert rdv(salon, jour, "08:30", duree=60).status_code == 409               # hors horaires
    assert rdv(salon, jour, "10:00").status_code == 201                         # bord à bord : OK
    assert rdv(salon, jour, "11:00", duree=240).status_code == 201              # 11 h – 15 h
    assert rdv(salon, jour, "12:00", duree=15).status_code == 409               # en plein milieu
    assert rdv(salon, jour, "15:00", duree=15).status_code == 201


def test_plusieurs_places():
    salon = nouveau_commerce()
    regler(salon, places=2)
    jour = prochain_jour_ouvert(salon).isoformat()
    assert rdv(salon, jour, "09:00").status_code == 201        # A : 9 h – 10 h
    assert rdv(salon, jour, "09:30").status_code == 201        # B : 9 h 30 – 10 h 30 (2 en même temps)
    assert rdv(salon, jour, "09:45", duree=15).status_code == 409   # 3 à 9 h 45 : non
    assert rdv(salon, jour, "10:00").status_code == 201        # à 10 h, A est parti : B + C
    assert rdv(salon, jour, "10:15", duree=15).status_code == 409   # B et C sont là
    assert len(salon.get(f"/api/agenda?debut={jour}").json()["rendez_vous"]) == 3


def test_deplacer_un_rendez_vous():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon).isoformat()
    a = rdv(salon, jour, "09:00", prenom="Ana").json()
    rdv(salon, jour, "11:00", prenom="Bea")
    # Sur lui-même (il chevauche son ancien créneau) : OK.
    assert salon.put(f"/api/agenda/{a['id']}", json={"jour": jour, "heure": "09:30", "duree": 60}).status_code == 200
    # Sur le créneau de Bea : refusé, et il reste où il était.
    r = salon.put(f"/api/agenda/{a['id']}", json={"jour": jour, "heure": "11:30", "duree": 60})
    assert r.status_code == 409 and "Bea" in r.json()["detail"]
    vue = salon.get(f"/api/agenda?debut={jour}").json()
    assert [x["heure"] for x in vue["rendez_vous"] if x["id"] == a["id"]] == ["09:30"]
    assert salon.put("/api/agenda/999999", json={"jour": jour, "heure": "14:00"}).status_code == 404


def test_les_clients_de_l_agenda():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon).isoformat()
    assert rdv(salon, jour, "09:00", tel="0388123456").status_code == 422      # un fixe
    r = rdv(salon, jour, "09:00", prenom="  yasmine  ", tel="06 98 77 66 55").json()
    assert r["client"]["prenom"] == "Yasmine" and r["client"]["telephone"] == "06 98 77 66 55"
    # Même numéro (écrit autrement) : c'est le même client, pas un doublon.
    r2 = rdv(salon, jour, "11:00", prenom="Yas", tel="+33698776655").json()
    assert r2["client"]["id"] == r["client"]["id"]
    with SessionLocal() as db:
        client = db.get(Client, r["client"]["id"])
        assert client.origine == "main" and client.prenom == "Yasmine"
    # Un client déjà connu, choisi dans la recherche.
    r3 = salon.post("/api/agenda", json={"client_id": r["client"]["id"], "jour": jour, "heure": "14:00"}).json()
    assert r3["client"]["id"] == r["client"]["id"]
    assert salon.post("/api/agenda", json={"client_id": 999999, "jour": jour, "heure": "16:00"}).status_code == 404


def test_un_commerce_ne_voit_pas_l_agenda_d_un_autre():
    lina = nouveau_commerce()
    autre = nouveau_commerce(nom="Barbeur", metier="barbier")
    jour = prochain_jour_ouvert(lina).isoformat()
    r = rdv(lina, jour, "10:00").json()
    assert autre.get(f"/api/agenda?debut={jour}").json()["rendez_vous"] == []
    assert autre.put(f"/api/agenda/{r['id']}", json={"jour": jour, "heure": "12:00"}).status_code == 404
    assert autre.post(f"/api/agenda/{r['id']}/venu").status_code == 404
    assert autre.delete(f"/api/agenda/{r['id']}").status_code == 404
    assert autre.post("/api/agenda", json={"client_id": r["client"]["id"], "jour": jour, "heure": "10:00"}).status_code == 404
    # Chaque commerce a son propre agenda : le même créneau est libre chez l'autre.
    assert rdv(autre, jour, "10:00").status_code == 201
    assert len(lina.get(f"/api/agenda?debut={jour}").json()["rendez_vous"]) == 1


def test_jours_fermes():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon)
    # Vacances ce jour-là.
    assert salon.post("/api/fermetures", json={"debut": jour.isoformat(), "fin": jour.isoformat(), "motif": "Congé"}).status_code == 201
    ferme = rdv(salon, jour.isoformat(), "10:00")
    assert ferme.status_code == 409 and "fermé" in ferme.json()["detail"]
    vue = salon.get(f"/api/agenda?debut={jour.isoformat()}").json()
    assert vue["jours"][jour.weekday()]["ferme"]
    # Fermé chaque semaine ce jour-là (un autre jour, une semaine plus tard).
    plus_tard = jour + timedelta(days=7)
    salon.put("/api/fermetures/semaine", json={"jours": [plus_tard.weekday()]})
    assert rdv(salon, plus_tard.isoformat(), "10:00").status_code == 409
    # Un jour férié.
    ferie = min(j for j in feries(date.today().year + 1) if j.weekday() != 6 and j.weekday() != plus_tard.weekday())
    assert rdv(salon, ferie.isoformat(), "10:00").status_code == 409


def test_venu_ne_double_pas_le_tampon():
    """Le client a scanné l'affiche aujourd'hui ET il avait rendez-vous : une seule visite."""
    salon = nouveau_commerce()
    code = code_de(salon)
    gel = prestation(salon, "Gel venu", 21)
    scanner(code, prenom="Lou", numero="0698123401", prestation_id=gel["id"], accord=True)
    lou = salon.get("/api/clients/recherche?q=Lou").json()["clients"][0]
    jour = prochain_jour_ouvert(salon).isoformat()
    r = salon.post("/api/agenda", json={"client_id": lou["id"], "jour": jour, "heure": "10:00"}).json()
    with SessionLocal() as db:   # le rendez-vous était à l'instant, le jour du scan
        db.get(RendezVous, r["id"]).debut = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    avant = salon.get(f"/api/clients/{lou['id']}").json()["visites"]
    assert salon.post(f"/api/agenda/{r['id']}/venu").json()["etat"] == "venu"
    assert salon.get(f"/api/clients/{lou['id']}").json()["visites"] == avant
    # Venu : on ne l'annule plus et on ne le déplace plus.
    assert salon.delete(f"/api/agenda/{r['id']}").status_code == 409
    assert salon.put(f"/api/agenda/{r['id']}", json={"jour": jour, "heure": "15:00"}).status_code == 409


def test_etats_des_rendez_vous():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon).isoformat()
    a = rdv(salon, jour, "10:00").json()
    assert a["etat"] == "a_venir"
    hier = date.today() - timedelta(days=1)
    while hier.weekday() == 6:
        hier -= timedelta(days=1)
    with SessionLocal() as db:   # c'était hier à 10 h, personne n'a cliqué « Venu »
        db.get(RendezVous, a["id"]).debut = datetime.combine(hier, time(10), PARIS).astimezone(timezone.utc)
        db.commit()
    vue = salon.get(f"/api/agenda?debut={hier.isoformat()}").json()
    passe = [x for x in vue["rendez_vous"] if x["id"] == a["id"]]
    assert passe and passe[0]["etat"] == "a_verifier" and passe[0]["jour"] == hier.isoformat()
    # Annuler un rendez-vous pas venu : il disparaît.
    assert salon.delete(f"/api/agenda/{a['id']}").status_code == 204
    assert all(x["id"] != a["id"] for x in salon.get(f"/api/agenda?debut={hier.isoformat()}").json()["rendez_vous"])


def _a_l_instant(rdv_id, **ecart):
    with SessionLocal() as db:
        db.get(RendezVous, rdv_id).debut = datetime.now(timezone.utc) - timedelta(**ecart)
        db.commit()


def test_scanner_l_affiche_passe_le_rendez_vous_a_venu():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon).isoformat()
    a = rdv(salon, jour, "10:00", prenom="Ines", tel="0698123410").json()
    autre = rdv(salon, jour, "15:00", prenom="Ines", tel="0698123410").json()  # un autre jour : on n'y touche pas
    _a_l_instant(a["id"], seconds=1)
    scanner(code_de(salon), prenom="Ines", numero="0698123410", accord=True)
    with SessionLocal() as db:
        assert db.get(RendezVous, a["id"]).venu_le is not None
        assert db.get(RendezVous, autre["id"]).venu_le is None


def test_pas_venu():
    salon = nouveau_commerce()
    jour = prochain_jour_ouvert(salon).isoformat()
    a = rdv(salon, jour, "10:00").json()
    assert salon.post(f"/api/agenda/{a['id']}/absent").status_code == 409, "il n'a pas encore eu lieu"
    _a_l_instant(a["id"], hours=2)
    r = salon.post(f"/api/agenda/{a['id']}/absent")
    assert r.status_code == 200 and r.json()["etat"] == "absent"
    fiche = salon.get(f"/api/clients/{a['client']['id']}").json()
    assert fiche["visites"] in (0, []) and not fiche.get("rendez_vous")
    # Une erreur ? On peut encore dire « Venu », ou le déplacer : il redevient à venir.
    assert salon.put(f"/api/agenda/{a['id']}", json={"jour": jour, "heure": "11:00"}).json()["etat"] == "a_venir"
    # Un autre commerce n'y touche pas.
    assert nouveau_commerce().post(f"/api/agenda/{a['id']}/absent").status_code == 404
