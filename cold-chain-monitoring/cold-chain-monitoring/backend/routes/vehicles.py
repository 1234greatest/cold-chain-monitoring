from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.errors import UniqueViolation

from backend.database import get_db
from backend.schemas import VehicleCreate, VehicleOut

router = APIRouter(prefix="/vehicles", tags=["vehicles"])

_SELECT = """
SELECT v.vehicle_id, v.registration_number, v.driver_name, v.vehicle_type, v.created_at,
       s.current_temperature, s.current_latitude, s.current_longitude, s.current_speed,
       s.connection_status, s.compliance_status, s.last_seen
FROM vehicles v LEFT JOIN vehicle_status s ON s.vehicle_id = v.vehicle_id
"""


def _get(conn, vehicle_id: str):
    row = conn.execute(_SELECT + " WHERE v.vehicle_id = %s", (vehicle_id,)).fetchone()
    if not row:
        raise HTTPException(404, f"Vehicle '{vehicle_id}' not found")
    return row


@router.get("", response_model=list[VehicleOut])
def list_vehicles(conn=Depends(get_db)):
    return conn.execute(_SELECT + " ORDER BY v.vehicle_id").fetchall()


@router.get("/{vehicle_id}", response_model=VehicleOut)
def get_vehicle(vehicle_id: str, conn=Depends(get_db)):
    return _get(conn, vehicle_id)


@router.post("", response_model=VehicleOut, status_code=201)
def create_vehicle(v: VehicleCreate, conn=Depends(get_db)):
    try:
        conn.execute(
            "INSERT INTO vehicles (vehicle_id, registration_number, driver_name, vehicle_type) VALUES (%s,%s,%s,%s)",
            (v.vehicle_id, v.registration_number, v.driver_name, v.vehicle_type),
        )
    except UniqueViolation:
        raise HTTPException(409, "vehicle_id or registration_number already exists")
    return _get(conn, v.vehicle_id)


@router.delete("/{vehicle_id}", status_code=204)
def delete_vehicle(vehicle_id: str, conn=Depends(get_db)):
    """Removes the vehicle and (via ON DELETE CASCADE) its telemetry, alerts and status."""
    cur = conn.execute("DELETE FROM vehicles WHERE vehicle_id = %s", (vehicle_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, f"Vehicle '{vehicle_id}' not found")
    return Response(status_code=204)
