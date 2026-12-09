"""Parking fee calculation.

Kept separate from the routes so the pricing rules can be tested on their own.
"""
import math
from datetime import datetime

# Rates in INR. A vehicle pays a flat fee for the first hour, then an hourly
# rate for every started hour after that, capped at a daily maximum.
RATES = {
    "car": {"first_hour": 40, "per_hour": 20, "daily_max": 300},
    "bike": {"first_hour": 20, "per_hour": 10, "daily_max": 150},
    "truck": {"first_hour": 80, "per_hour": 40, "daily_max": 600},
}

GRACE_MINUTES = 10  # leaving within 10 minutes is free


def calculate_fee(vehicle_type: str, entry: datetime, exit_: datetime) -> dict:
    """Return the fee breakdown for one parking session."""
    if vehicle_type not in RATES:
        raise ValueError(f"unknown vehicle type: {vehicle_type}")
    if exit_ < entry:
        raise ValueError("exit time is before entry time")

    rate = RATES[vehicle_type]
    minutes = (exit_ - entry).total_seconds() / 60

    if minutes <= GRACE_MINUTES:
        return {"minutes": round(minutes), "hours_billed": 0, "amount": 0}

    hours = math.ceil(minutes / 60)
    full_days, rem_hours = divmod(hours, 24)

    amount = full_days * rate["daily_max"]
    if rem_hours:
        partial = rate["first_hour"] + (rem_hours - 1) * rate["per_hour"]
        amount += min(partial, rate["daily_max"])

    return {"minutes": round(minutes), "hours_billed": hours, "amount": amount}
