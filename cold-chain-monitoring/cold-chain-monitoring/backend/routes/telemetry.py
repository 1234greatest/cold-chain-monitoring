import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.alert_engine import ingest_reading
from backend.database import get_db
from backend.schemas import TelemetryAccepted, TelemetryIn, TelemetryOut

router = APIRouter(prefix="/telemetry", tags=["telemetry"])
log = logging.getLogger("coldchain.telemetry")

_COLS = "id, vehicle_id, temperature, latitude, longitude, speed, humidity, vehicle_state, recorded_at"


@router.post("", response_model=TelemetryAccepted, status_code=201)
def post_telemetry(reading: TelemetryIn, conn=Depends(get_db)):
    """Validate, store and evaluate one reading (alerts are opened/resolved here)."""
    result = ingest_reading(conn, reading)
    log.info("%s %.1fC -> %s", reading.vehicle_id, reading.temperature, result["compliance_status"])
    return result


def _query(conn, vehicle_id: Optional[str], start: Optional[datetime], end: Optional[datetime], limit: int):
    return conn.execute(
        f"""SELECT {_COLS} FROM telemetry
            WHERE (%s::text IS NULL OR vehicle_id = %s)
              AND (%s::timestamptz IS NULL OR recorded_at >= %s)
              AND (%s::timestamptz IS NULL OR recorded_at <= %s)
            ORDER BY recorded_at DESC LIMIT %s""",
        (vehicle_id, vehicle_id, start, start, end, end, limit),
    ).fetchall()


@router.get("", response_model=list[TelemetryOut])
def list_telemetry(vehicle_id: Optional[str] = None, start: Optional[datetime] = None,
                   end: Optional[datetime] = None, limit: int = Query(100, ge=1, le=5000),
                   conn=Depends(get_db)):
    return _query(conn, vehicle_id, start, end, limit)


@router.get("/{vehicle_id}/latest", response_model=TelemetryOut)
def latest(vehicle_id: str, conn=Depends(get_db)):
    rows = _query(conn, vehicle_id, None, None, 1)
    if not rows:
        raise HTTPException(404, f"No telemetry for '{vehicle_id}'")
    return rows[0]


@router.get("/{vehicle_id}", response_model=list[TelemetryOut])
def vehicle_telemetry(vehicle_id: str, start: Optional[datetime] = None, end: Optional[datetime] = None,
                      limit: int = Query(100, ge=1, le=5000), conn=Depends(get_db)):
    if not conn.execute("SELECT 1 FROM vehicles WHERE vehicle_id = %s", (vehicle_id,)).fetchone():
        raise HTTPException(404, f"Vehicle '{vehicle_id}' not found")
    return _query(conn, vehicle_id, start, end, limit)
