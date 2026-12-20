"""Avis Google : proposé sur la carte à partir de la 2e visite, jusqu'à ce que le client ouvre le lien."""
from test_scenarios import code_de, nouveau_commerce, prestation, reculer, scanner

LIEN = "https://g.page/r/exemple/review"


def regler_avis(salon, lien, actif=True):
    moi = salon.get("/api/moi").json()
    r = salon.put("/api/moi", json={"nom": moi["nom"], "metier": moi["metier"], "ville": moi["ville"],
                                    "lien_avis_google": lien, "avis_actif": actif})
    assert r.status_code == 200, r.text
    return r.json()


def test_parcours_de_l_avis():
    salon = nouveau_commerce()
    assert regler_avis(salon, LIEN)["avis_actif"] is True
    code = code_de(salon)
    gel = prestation(salon, "Gel avis", 21)
    tel, r = scanner(code, prenom="Sarah", numero="0699660001", prestation_id=gel["id"])
    assert r.json()["proposer_avis"] is False, "pas à la 1re visite"
    reculer(code, "+33699660001", 20)
    _, r = scanner(code, telephone=tel, prestation_id=gel["id"])
    assert r.json()["nouvelle_visite"] and r.json()["proposer_avis"] is True

    ouvert = tel.get(f"/c/{code}/avis", follow_redirects=False)
    assert ouvert.status_code == 303 and ouvert.headers["location"] == LIEN
    assert tel.get(f"/api/c/{code}").json()["client"]["proposer_avis"] is False, "une seule fois"
    avis = salon.get("/api/comptoir?periode=mois").json()["avis"]
    assert avis == {"actif": True, "periode": 1, "total": 1}


def test_sans_lien_ou_desactive_rien_n_est_propose():
    salon = nouveau_commerce()
    code = code_de(salon)
    tel, _ = scanner(code, prenom="Ines", numero="0699660002")
    reculer(code, "+33699660002", 20)
    _, r = scanner(code, telephone=tel)
    assert r.json()["proposer_avis"] is False
    assert tel.get(f"/c/{code}/avis", follow_redirects=False).headers["location"] == f"/c/{code}"
    regler_avis(salon, LIEN, actif=False)
    assert tel.get(f"/api/c/{code}").json()["client"]["proposer_avis"] is False
    assert salon.get("/api/comptoir").json()["avis"]["actif"] is False


def test_le_metier_ne_change_pas():
    from test_scenarios import nouveau_commerce
    salon = nouveau_commerce()
    moi = salon.get("/api/moi").json()
    r = salon.put("/api/moi", json={"nom": moi["nom"], "metier": "garage", "ville": moi["ville"], "lien_avis_google": ""})
    assert r.status_code == 200 and r.json()["metier"] == moi["metier"]
    r = salon.put("/api/moi", json={"nom": "Nouveau nom", "ville": moi["ville"], "lien_avis_google": ""})
    assert r.status_code == 200 and r.json()["nom"] == "Nouveau nom" and r.json()["metier"] == moi["metier"]


def test_modele_d_affiche():
    from test_scenarios import nouveau_commerce
    salon = nouveau_commerce()
    a = salon.get("/api/affiche").json()
    assert a["modele"] == "classique" and a["metier"] == "onglerie"
    corps = {k: a[k] for k in ("couleur", "phrase", "phrase_perso", "recompense", "recompense_perso", "tampons")}
    assert salon.put("/api/affiche", json={**corps, "modele": "telephone"}).json()["modele"] == "telephone"
    # Sans « modele », on ne touche pas au modèle choisi.
    assert salon.put("/api/affiche", json=corps).json()["modele"] == "telephone"
    assert salon.put("/api/affiche", json={**corps, "modele": "poster"}).status_code == 422
