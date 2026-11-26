"""Integration tests for the alert scenarios (Tests 2, 3, 5 from the brief + prolonged violation).
Test 1 (normal) is in test_telemetry.py; Test 4 (offline after 5 min) is a manual demo - see README."""
from datetime import datetime, timedelta, timezone

import requests

from tests.conftest import BASE_URL, alerts_for, needs_api, post_reading, vehicle_state

pytestmark = needs_api


def test_high_temperature_is_critical(vehicle):
    r = post_reading(vehicle, 12)
    assert r.json()["compliance_status"] == "CRITICAL"
    high = [a for a in alerts_for(vehicle) if a["alert_type"] == "HIGH_TEMPERATURE"]
    assert len(high) == 1 and high[0]["severity"] == "CRITICAL" and high[0]["status"] == "ACTIVE"
    assert vehicle_state(vehicle)["compliance_status"] == "CRITICAL"


def test_repeated_violation_does_not_duplicate_alert(vehicle):
    for _ in range(3):
        post_reading(vehicle, 12)
    assert len([a for a in alerts_for(vehicle) if a["alert_type"] == "HIGH_TEMPERATURE"]) == 1


def test_low_temperature_is_warning(vehicle):
    post_reading(vehicle, -2)
    low = [a for a in alerts_for(vehicle) if a["alert_type"] == "LOW_TEMPERATURE"]
    assert len(low) == 1 and low[0]["severity"] == "WARNING"
    assert vehicle_state(vehicle)["compliance_status"] == "WARNING"


def test_recovery_resolves_alert_and_records_recovery(vehicle):
    post_reading(vehicle, 12)
    r = post_reading(vehicle, 4)
    assert r.json()["compliance_status"] == "NORMAL" and r.json()["alerts_resolved"]
    alerts = alerts_for(vehicle)
    high = next(a for a in alerts if a["alert_type"] == "HIGH_TEMPERATURE")
    assert high["status"] == "RESOLVED" and high["resolved_at"]
    assert any(a["alert_type"] == "RECOVERY" for a in alerts)
    assert vehicle_state(vehicle)["compliance_status"] == "NORMAL"


def test_prolonged_violation_after_five_minutes(vehicle):
    now = datetime.now(timezone.utc)
    post_reading(vehicle, 12, recorded_at=now - timedelta(minutes=6))   # streak starts 6 min ago
    post_reading(vehicle, 12, recorded_at=now)
    prolonged = [a for a in alerts_for(vehicle) if a["alert_type"] == "PROLONGED_VIOLATION"]
    assert len(prolonged) == 1 and prolonged[0]["severity"] == "CRITICAL"


def test_manual_resolve_endpoint(vehicle):
    post_reading(vehicle, 12)
    alert = next(a for a in alerts_for(vehicle) if a["status"] == "ACTIVE")
    r = requests.patch(f"{BASE_URL}/alerts/{alert['id']}/resolve")
    assert r.status_code == 200 and r.json()["status"] == "RESOLVED"
    assert requests.patch(f"{BASE_URL}/alerts/{alert['id']}/resolve").status_code == 409
    assert requests.patch(f"{BASE_URL}/alerts/999999999/resolve").status_code == 404
