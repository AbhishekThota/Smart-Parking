from datetime import datetime, timedelta

import pytest

from app.billing import calculate_fee

T0 = datetime(2026, 12, 1, 9, 0)


def fee(vtype, minutes):
    return calculate_fee(vtype, T0, T0 + timedelta(minutes=minutes))["amount"]


def test_grace_period_is_free():
    assert fee("car", 10) == 0


def test_first_hour_flat_rate():
    assert fee("car", 11) == 40
    assert fee("car", 60) == 40


def test_each_started_hour_after_first():
    assert fee("car", 61) == 60       # 2 hours
    assert fee("car", 180) == 80      # 3 hours


def test_daily_cap():
    assert fee("car", 23 * 60) == 300


def test_multi_day():
    assert fee("car", 24 * 60 + 30) == 300 + 40


def test_bike_rates():
    assert fee("bike", 120) == 30


def test_invalid_inputs():
    with pytest.raises(ValueError):
        calculate_fee("bus", T0, T0)
    with pytest.raises(ValueError):
        calculate_fee("car", T0, T0 - timedelta(minutes=1))
