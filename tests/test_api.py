from datetime import timedelta

import mongomock
import pytest

from app import create_app


@pytest.fixture
def client():
    db = mongomock.MongoClient().smart_parking
    app = create_app(db=db, total_slots=2)
    app.config["TESTING"] = True
    with app.test_client() as c:
        c.db = db
        yield c


def park(client, plate, vtype="car"):
    return client.post("/api/entry", json={"plate": plate, "vehicle_type": vtype})


def test_entry_normalises_plate(client):
    r = park(client, "ts 09 ea-1234")
    assert r.status_code == 201
    assert r.json["plate"] == "TS09EA1234"
    assert client.get("/api/slots").json == {"total": 2, "occupied": 1, "free": 1}


def test_duplicate_entry_rejected(client):
    park(client, "TS09EA1234")
    assert park(client, "TS09EA1234").status_code == 409


def test_full_parking_rejected(client):
    park(client, "AP01AA1111")
    park(client, "AP01AA2222")
    r = park(client, "AP01AA3333")
    assert r.status_code == 409 and "full" in r.json["error"]


def test_exit_within_grace_is_free(client):
    park(client, "TS09EA1234")
    r = client.post("/api/exit", json={"plate": "TS09EA1234"})
    assert r.json["amount"] == 0 and r.json["status"] == "paid"


def test_exit_bills_and_pay_flow(client):
    sid = park(client, "TS09EA1234").json["id"]
    # move the entry time back 2.5 hours
    s = client.db.sessions.find_one({"plate": "TS09EA1234"})
    client.db.sessions.update_one({"_id": s["_id"]},
                                  {"$set": {"entry_time": s["entry_time"] - timedelta(hours=2, minutes=30)}})

    bill = client.post("/api/exit", json={"plate": "TS09EA1234"}).json
    assert bill["amount"] == 80 and bill["status"] == "awaiting_payment"

    qr = client.get(f"/api/bills/{sid}/qr")
    assert qr.status_code == 200 and qr.mimetype == "image/png"

    paid = client.post(f"/api/bills/{sid}/pay").json
    assert paid["status"] == "paid"
    assert client.post(f"/api/bills/{sid}/pay").status_code == 409


def test_exit_unknown_plate(client):
    assert client.post("/api/exit", json={"plate": "XX00XX0000"}).status_code == 404


def test_bad_vehicle_type(client):
    assert park(client, "TS09EA1234", "bus").status_code == 400


def test_image_upload_without_model_returns_503(client):
    import io
    r = client.post("/api/entry", data={"image": (io.BytesIO(b"fake"), "gate.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 503


def test_daily_report(client):
    park(client, "TS09EA1234")
    client.post("/api/exit", json={"plate": "TS09EA1234"})
    report = client.get("/api/reports/daily").json
    assert report[0]["vehicles"] == 1 and report[0]["revenue"] == 0
