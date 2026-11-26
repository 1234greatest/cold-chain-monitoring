import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from backend.database import get_db
from backend.models import AlertStatus, Severity
from backend.schemas import AlertOut

router = APIRouter(prefix="/alerts", tags=["alerts"])
log = logging.getLogger("coldchain.alerts")

_COLS = "id, vehicle_id, alert_type, temperature, severity, message, created_at, resolved_at, status"


@router.get("", response_model=list[AlertOut])
def list_alerts(vehicle_id: Optional[str] = None, severity: Optional[Severity] = None,
                status: Optional[AlertStatus] = None, limit: int = Query(100, ge=1, le=1000),
                conn=Depends(get_db)):
    sev = severity.value if severity else None
    st = status.value if status else None
    return conn.execute(
        f"""SELECT {_COLS} FROM alerts
            WHERE (%s::text IS NULL OR vehicle_id = %s)
              AND (%s::text IS NULL OR severity = %s)
              AND (%s::text IS NULL OR status = %s)
            ORDER BY created_at DESC LIMIT %s""",
        (vehicle_id, vehicle_id, sev, sev, st, st, limit),
    ).fetchall()


# NOTE: fixed paths are declared BEFORE "/{alert_id}" so they are not captured by it.
@router.get("/active", response_model=list[AlertOut])
def active_alerts(conn=Depends(get_db)):
    return conn.execute(
        f"SELECT {_COLS} FROM alerts WHERE status = 'ACTIVE' ORDER BY created_at DESC").fetchall()


@router.post("/grafana-webhook", status_code=202)
async def grafana_webhook(request: Request):
    """Receives Grafana alert notifications (the default contact point). It only logs them;
    the authoritative alert records are written by the ingestion engine."""
    payload = await request.json()
    for a in payload.get("alerts", []):
        log.warning("GRAFANA %s | %s | %s", a.get("status"), a.get("labels", {}).get("alertname"),
                    a.get("annotations", {}).get("summary", ""))
    return {"received": len(payload.get("alerts", []))}


@router.get("/{alert_id}", response_model=AlertOut)
def get_alert(alert_id: int, conn=Depends(get_db)):
    row = conn.execute(f"SELECT {_COLS} FROM alerts WHERE id = %s", (alert_id,)).fetchone()
    if not row:
        raise HTTPException(404, f"Alert {alert_id} not found")
    return row


@router.patch("/{alert_id}/resolve", response_model=AlertOut)
def resolve_alert(alert_id: int, conn=Depends(get_db)):
    row = conn.execute(
        f"""UPDATE alerts SET status = 'RESOLVED', resolved_at = now()
            WHERE id = %s AND status = 'ACTIVE' RETURNING {_COLS}""", (alert_id,)).fetchone()
    if row:
        return row
    if conn.execute("SELECT 1 FROM alerts WHERE id = %s", (alert_id,)).fetchone():
        raise HTTPException(409, f"Alert {alert_id} is already resolved")
    raise HTTPException(404, f"Alert {alert_id} not found")
