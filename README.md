# Smart Parking System

A parking-lot backend built with Flask and MongoDB. It records when vehicles enter and leave, works out the fee, and generates a UPI QR code so the driver can pay at the exit gate. A YOLOv8 + EasyOCR step can read the number plate from a gate camera image, so the attendant doesn't have to type it.

## Features

- **Entry / exit** by plate number (typed, or read from a gate image)
- **Billing**: 10-minute free grace period, flat first hour, hourly after that, daily cap; separate rates for car, bike and truck
- **UPI QR code** for each bill, plus a "mark paid" endpoint
- **Live slot count** (total / occupied / free); rejects entries when the lot is full or the vehicle is already inside
- **Daily revenue report** built with a MongoDB aggregation pipeline
- Small **dashboard** at `/` for the gate attendant

## Tech

Python, Flask, MongoDB (PyMongo), qrcode, YOLOv8 (Ultralytics) + EasyOCR for plates (optional), pytest + mongomock for tests.

## Run it

```bash
pip install -r requirements.txt
# MongoDB running locally on 27017, or set MONGO_URI
python run.py
```

Open http://localhost:5000.

To read plates from images, also install the optional packages and point `PLATE_MODEL` at a YOLOv8 licence-plate weights file:

```bash
pip install ultralytics easyocr opencv-python
export PLATE_MODEL=weights/plate.pt
```

Without a model the API still works; send the plate as JSON.

## API

| Method | Path | What it does |
|---|---|---|
| GET | `/api/slots` | total, occupied and free slots |
| POST | `/api/entry` | `{"plate": "TS09EA1234", "vehicle_type": "car"}` or multipart `image` |
| POST | `/api/exit` | closes the session and returns the bill |
| GET | `/api/sessions?status=parked` | list sessions (filter by status or plate) |
| GET | `/api/bills/<id>/qr` | UPI QR code (PNG) for the bill |
| POST | `/api/bills/<id>/pay` | mark a bill as paid |
| GET | `/api/reports/daily` | vehicles and revenue per day |

## Tests

```bash
pytest
```

The tests use mongomock, so MongoDB isn't needed to run them.

## Project layout

```
app/
  __init__.py     app factory, Mongo connection, indexes
  routes.py       REST API and dashboard
  billing.py      fee rules
  detector.py     YOLOv8 + EasyOCR plate reader (optional)
  templates/      dashboard
tests/            pytest suite
```
