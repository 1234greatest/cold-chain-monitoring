"""Shared fixtures. Integration tests need the stack running (docker compose up) and are skipped otherwise."""
import os
import uuid
from datetime import datetime, timezone

import pytest
import requests

BASE_URL = os.getenv("API_URL", "http://localhost:8000")


def api_up() -> bool:
    try:
        return requests.get(f"{BASE_URL}/health", timeout=2).status_code == 200
    except requests.RequestException:
        return False


needs_api = pytest.mark.skipif(not api_up(), reason=f"API not reachable at {BASE_URL}")


@pytest.fixture
def vehicle():
    """A throw-away vehicle so tests never disturb the demo fleet; deleted afterwards."""
    suffix = uuid.uuid4().hex[:6].upper()
    vid = f"TST{suffix}"
    r = requests.post(f"{BASE_URL}/vehicles", json={
        "vehicle_id": vid, "registration_number": f"T-{suffix}", "driver_name": "Test Driver"})
    assert r.status_code == 201, r.text
    yield vid
    requests.delete(f"{BASE_URL}/vehicles/{vid}")


def post_reading(vid, temp, recorded_at=None, **extra):
    body = {"vehicle_id": vid, "temperature": temp, "latitude": -17.83, "longitude": 31.05,
            "speed": 40, "humidity": 60}
    body.update(extra)
    if recorded_at:
        body["recorded_at"] = recorded_at.astimezone(timezone.utc).isoformat()
    return requests.post(f"{BASE_URL}/telemetry", json=body)


def alerts_for(vid, **params):
    r = requests.get(f"{BASE_URL}/alerts", params={"vehicle_id": vid, **params})
    assert r.status_code == 200
    return r.json()


def vehicle_state(vid):
    return requests.get(f"{BASE_URL}/vehicles/{vid}").json()
