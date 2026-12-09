import io
from datetime import datetime, timezone

import qrcode
from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, current_app, jsonify, render_template, request, send_file

from .billing import RATES, calculate_fee
from .detector import PlateDetector, normalise_plate

bp = Blueprint("parking", __name__)
detector = PlateDetector()


def db():
    return current_app.config["DB"]


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def serialize(s):
    s = dict(s)
    s["id"] = str(s.pop("_id"))
    for k in ("entry_time", "exit_time", "paid_at"):
        if s.get(k):
            s[k] = s[k].isoformat() + "Z"
    return s


def find_session(session_id):
    try:
        return db().sessions.find_one({"_id": ObjectId(session_id)})
    except InvalidId:
        return None


def plate_from_request():
    """Plate comes from the JSON body, or is read from an uploaded gate image."""
    if request.is_json:
        plate = (request.get_json(silent=True) or {}).get("plate", "")
        return normalise_plate(plate), request.get_json().get("vehicle_type", "car")

    image = request.files.get("image")
    if image is None:
        return "", request.form.get("vehicle_type", "car")
    if not detector.available:
        raise RuntimeError("plate detection model not configured; send the plate as JSON")
    import cv2
    import numpy as np
    frame = cv2.imdecode(np.frombuffer(image.read(), np.uint8), cv2.IMREAD_COLOR)
    return detector.read_plate(frame) or "", request.form.get("vehicle_type", "car")


@bp.get("/")
def dashboard():
    return render_template("index.html")


@bp.get("/api/slots")
def slots():
    total = current_app.config["TOTAL_SLOTS"]
    occupied = db().sessions.count_documents({"status": "parked"})
    return jsonify(total=total, occupied=occupied, free=total - occupied)


@bp.post("/api/entry")
def entry():
    try:
        plate, vtype = plate_from_request()
    except RuntimeError as e:
        return jsonify(error=str(e)), 503

    if not plate:
        return jsonify(error="no plate number given or detected"), 400
    if vtype not in RATES:
        return jsonify(error=f"vehicle_type must be one of {list(RATES)}"), 400
    if db().sessions.find_one({"plate": plate, "status": "parked"}):
        return jsonify(error=f"{plate} is already inside"), 409
    if db().sessions.count_documents({"status": "parked"}) >= current_app.config["TOTAL_SLOTS"]:
        return jsonify(error="parking is full"), 409

    doc = {"plate": plate, "vehicle_type": vtype, "entry_time": now(), "status": "parked"}
    doc["_id"] = db().sessions.insert_one(doc).inserted_id
    return jsonify(serialize(doc)), 201


@bp.post("/api/exit")
def exit_():
    try:
        plate, _ = plate_from_request()
    except RuntimeError as e:
        return jsonify(error=str(e)), 503

    session = db().sessions.find_one({"plate": plate, "status": "parked"})
    if not session:
        return jsonify(error=f"no parked vehicle with plate {plate}"), 404

    exit_time = now()
    fee = calculate_fee(session["vehicle_type"], session["entry_time"], exit_time)
    status = "paid" if fee["amount"] == 0 else "awaiting_payment"
    db().sessions.update_one({"_id": session["_id"]},
                             {"$set": {"exit_time": exit_time, "status": status, **fee}})
    return jsonify(serialize(db().sessions.find_one({"_id": session["_id"]})))


@bp.get("/api/sessions")
def sessions():
    query = {}
    if request.args.get("status"):
        query["status"] = request.args["status"]
    if request.args.get("plate"):
        query["plate"] = normalise_plate(request.args["plate"])
    docs = db().sessions.find(query).sort("entry_time", -1).limit(100)
    return jsonify([serialize(d) for d in docs])


@bp.get("/api/bills/<session_id>/qr")
def bill_qr(session_id):
    """UPI QR code for the bill, scanned at the exit gate to pay."""
    s = find_session(session_id)
    if not s or "amount" not in s:
        return jsonify(error="bill not found"), 404
    upi_id = current_app.config.get("UPI_ID", "smartparking@upi")
    uri = f"upi://pay?pa={upi_id}&pn=SmartParking&am={s['amount']}&cu=INR&tn=Parking-{s['plate']}"
    buf = io.BytesIO()
    qrcode.make(uri).save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@bp.post("/api/bills/<session_id>/pay")
def pay(session_id):
    s = find_session(session_id)
    if not s:
        return jsonify(error="bill not found"), 404
    if s["status"] != "awaiting_payment":
        return jsonify(error=f"bill is {s['status']}"), 409
    db().sessions.update_one({"_id": s["_id"]}, {"$set": {"status": "paid", "paid_at": now()}})
    return jsonify(serialize(db().sessions.find_one({"_id": s["_id"]})))


@bp.get("/api/reports/daily")
def daily_report():
    """Revenue and vehicle count per day (MongoDB aggregation)."""
    pipeline = [
        {"$match": {"status": "paid"}},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$exit_time"}},
            "vehicles": {"$sum": 1},
            "revenue": {"$sum": "$amount"},
        }},
        {"$sort": {"_id": -1}},
    ]
    return jsonify([{"date": r["_id"], "vehicles": r["vehicles"], "revenue": r["revenue"]}
                    for r in db().sessions.aggregate(pipeline)])
