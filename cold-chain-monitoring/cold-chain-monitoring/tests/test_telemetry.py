"""Unit tests (always run) + telemetry ingestion integration tests (need the API)."""
import random

import pytest
import requests
from pydantic import ValidationError

from backend.models import ComplianceStatus, Settings, classify_temperature
from backend.schemas import TelemetryIn
from simulator.gps_generator import ROUTES, GPSTracker, haversine_m
from simulator.temperature_generator import TemperatureModel
from tests.conftest import BASE_URL, needs_api, post_reading, vehicle_state

S = Settings(temp_min=2, temp_max=8)


# ------------------------------------------------------------------ unit tests
@pytest.mark.parametrize("t,expected", [
    (5, ComplianceStatus.NORMAL), (2, ComplianceStatus.NORMAL), (8, ComplianceStatus.NORMAL),
    (8.01, ComplianceStatus.CRITICAL), (12, ComplianceStatus.CRITICAL),
    (1.99, ComplianceStatus.WARNING), (-2, ComplianceStatus.WARNING)])
def test_classification(t, expected):
    assert classify_temperature(t, S) == expected


def test_schema_rejects_impossible_values():
    for bad in ({"temperature": 500}, {"latitude": 95}, {"longitude": -200}, {"speed": -1}, {"humidity": 120}):
        body = {"vehicle_id": "VH001", "temperature": 5, "latitude": 0, "longitude": 0, **bad}
        with pytest.raises(ValidationError):
            TelemetryIn(**body)


def test_schema_defaults_timestamp_to_utc():
    t = TelemetryIn(vehicle_id="VH001", temperature=5, latitude=0, longitude=0)
    assert t.recorded_at.tzinfo is not None


def test_normal_temperature_model_never_violates():
    m = TemperatureModel(5.0, random.Random(1))
    assert all(2 <= m.step() <= 8 for _ in range(2000))


def test_high_then_recover_model():
    m = TemperatureModel(5.0, random.Random(2))
    m.set_mode("high")
    assert max(m.step() for _ in range(10)) > 8
    m.set_mode("normal")
    for _ in range(40):
        t = m.step()
    assert 2 <= t <= 8


def test_low_mode_goes_below_range():
    m = TemperatureModel(5.0, random.Random(3))
    m.set_mode("low")
    assert min(m.step() for _ in range(10)) < 2


def test_gps_tracker_moves_and_stays_near_route():
    g = GPSTracker(ROUTES["VH001"], random.Random(4))
    start = (g.lat, g.lon)
    for _ in range(100):
        lat, lon = g.step(50, 5)
    assert haversine_m(start, (lat, lon)) > 0
    assert -18.0 < lat < -17.6 and 30.9 < lon < 31.2


# ----------------------------------------------------------- integration tests
@needs_api
def test_normal_reading_is_stored_and_status_normal(vehicle):
    r = post_reading(vehicle, 5.0)
    assert r.status_code == 201 and r.json()["compliance_status"] == "NORMAL"
    latest = requests.get(f"{BASE_URL}/telemetry/{vehicle}/latest").json()
    assert latest["temperature"] == 5.0
    st = vehicle_state(vehicle)
    assert st["connection_status"] == "ONLINE" and st["compliance_status"] == "NORMAL"


@needs_api
def test_invalid_reading_rejected(vehicle):
    assert post_reading(vehicle, 500).status_code == 422


@needs_api
def test_unknown_vehicle_returns_404():
    assert post_reading("NOPE999", 5).status_code == 404


@needs_api
def test_duplicate_vehicle_conflict(vehicle):
    r = requests.post(f"{BASE_URL}/vehicles", json={
        "vehicle_id": vehicle, "registration_number": "X-DUP", "driver_name": "Dup Driver"})
    assert r.status_code == 409
