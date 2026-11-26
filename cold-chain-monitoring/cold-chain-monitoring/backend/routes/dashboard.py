from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.database import get_db
from backend.models import settings
from backend.schemas import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(conn=Depends(get_db)):
    fleet = conn.execute(
        """SELECT count(*) AS total,
                  count(*) FILTER (WHERE connection_status = 'ONLINE')  AS active,
                  count(*) FILTER (WHERE connection_status = 'OFFLINE') AS offline,
                  count(*) FILTER (WHERE compliance_status = 'CRITICAL' AND connection_status = 'ONLINE') AS critical,
                  count(*) FILTER (WHERE compliance_status = 'WARNING'  AND connection_status = 'ONLINE') AS warning,
                  round(avg(current_temperature) FILTER (WHERE connection_status = 'ONLINE'), 1) AS avg_temp
           FROM vehicle_status""").fetchone()
    alerts_today = conn.execute(
        """SELECT count(*) AS n FROM alerts
           WHERE alert_type <> 'RECOVERY' AND created_at >= date_trunc('day', now())""").fetchone()["n"]
    compliance = conn.execute(
        """SELECT round(100.0 * count(*) FILTER (WHERE temperature BETWEEN %s AND %s) / NULLIF(count(*), 0), 1) AS pct
           FROM telemetry WHERE recorded_at >= now() - interval '24 hours'""",
        (settings.temp_min, settings.temp_max)).fetchone()["pct"]
    total = fleet["total"]
    return DashboardSummary(
        total_vehicles=total, active_vehicles=fleet["active"], offline_vehicles=fleet["offline"],
        critical_vehicles=fleet["critical"], warning_vehicles=fleet["warning"],
        average_temperature=fleet["avg_temp"],
        availability_pct=round(100.0 * fleet["active"] / total, 1) if total else None,
        alerts_today=alerts_today, compliance_pct_24h=compliance)


@router.get("/vehicle-status")
def vehicle_status(conn=Depends(get_db)):
    return conn.execute(
        """SELECT vehicle_id, current_temperature, current_latitude, current_longitude, current_speed,
                  connection_status, compliance_status, display_status, last_seen
           FROM v_fleet_status ORDER BY status_code DESC, current_temperature DESC NULLS LAST""").fetchall()


@router.get("/temperature-trends")
def temperature_trends(vehicle_id: Optional[str] = None,
                       minutes: int = Query(60, ge=1, le=10080),
                       bucket_seconds: int = Query(30, ge=5, le=3600),
                       conn=Depends(get_db)):
    """Bucketed (TimescaleDB time_bucket) min/avg/max temperature per vehicle."""
    return conn.execute(
        """SELECT time_bucket(%s * interval '1 second', recorded_at) AS bucket, vehicle_id,
                  round(avg(temperature), 2) AS avg_temperature,
                  min(temperature) AS min_temperature, max(temperature) AS max_temperature
           FROM telemetry
           WHERE recorded_at >= now() - (%s * interval '1 minute')
             AND (%s::text IS NULL OR vehicle_id = %s)
           GROUP BY 1, 2 ORDER BY 1, 2""",
        (bucket_seconds, minutes, vehicle_id, vehicle_id)).fetchall()
