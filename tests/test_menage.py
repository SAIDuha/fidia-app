"""Un client sans passage depuis 3 ans est supprimé ; les autres restent."""
from app.db import SessionLocal
from app.menage import oublier_anciens
from app.models import Client, Sms, Visite

from test_scenarios import code_de, nouveau_commerce, prestation, reculer, scanner


def test_les_clients_partis_depuis_3_ans_sont_oublies():
    salon = nouveau_commerce()
    code = code_de(salon)
    pose = prestation(salon, "Pose", 28)
    scanner(code, prenom="Ancien", numero="0699880001", prestation_id=pose["id"], accord=True)
    scanner(code, prenom="Fidele", numero="0699880002", prestation_id=pose["id"], accord=True)
    reculer(code, "+33699880001", 3 * 365 + 2)
    reculer(code, "+33699880002", 3 * 365 - 30)
    salon.post("/api/sms/tournee")  # une relance pour chacun, pour vérifier qu'elle part avec
    with SessionLocal() as db:
        ancien = db.query(Client).filter(Client.telephone == "+33699880001").one().id
        assert oublier_anciens(db) >= 1
        assert db.get(Client, ancien) is None
        assert db.query(Visite).filter(Visite.client_id == ancien).count() == 0
        assert db.query(Sms).filter(Sms.client_id == ancien).count() == 0
        assert db.query(Client).filter(Client.telephone == "+33699880002").count() == 1
        assert oublier_anciens(db) == 0
