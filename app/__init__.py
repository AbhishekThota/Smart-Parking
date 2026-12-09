import os

from flask import Flask
from pymongo import MongoClient


def create_app(db=None, total_slots=None):
    """App factory. Tests pass in a mongomock database."""
    app = Flask(__name__)
    app.config["TOTAL_SLOTS"] = total_slots or int(os.getenv("TOTAL_SLOTS", 50))

    if db is None:
        client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
        db = client[os.getenv("MONGO_DB", "smart_parking")]
    app.config["DB"] = db

    db.sessions.create_index("plate")
    db.sessions.create_index("status")

    from .routes import bp
    app.register_blueprint(bp)
    return app
