"""
Ingestion + alert logic.

Every telemetry reading goes through ingest_reading(), which in ONE transaction:
  1. stores the reading,
  2. updates the vehicle's current status,
  3. opens / resolves alerts (high, low, prolonged, recovery, back-online).
A background thread additionally marks silent vehicles OFFLINE and raises offline alerts.
"""
import logging
import threading
from typing import Optional

from backend.database import get_conn
from backend.models import (AlertType, ComplianceStatus, Severity, classify_temperature, settings)
from backend.schemas import TelemetryIn

log = logging.getLogger("coldchain.engine")


class VehicleNotFound(Exception):
    pass


def open_alert(cur, vehicle_id: str, alert_type: AlertType, severity: Severity,
               temperature: Optional[float], message: str) -> Optional[int]:
    """Insert an ACTIVE alert unless one of the same type is already active (unique index)."""
    cur.execute(
        """INSERT INTO alerts (vehicle_id, alert_type, temperature, severity, message, status)
           VALUES (%s, %s, %s, %s, %s, 'ACTIVE')
           ON CONFLICT (vehicle_id, alert_type) WHERE status = 'ACTIVE' DO NOTHING
           RETURNING id""",
        (vehicle_id, alert_type.value, temperature, severity.value, message),
    )
    row = cur.fetchone()
    if row:
        log.warning("ALERT %s %s: %s", severity.value, vehicle_id, message)
    return row["id"] if row else None


def resolve_alerts(cur, vehicle_id: str, types: list[AlertType]) -> list[int]:
    cur.execute(
        """UPDATE alerts SET status = 'RESOLVED', resolved_at = now()
           WHERE vehicle_id = %s AND status = 'ACTIVE' AND alert_type = ANY(%s)
           RETURNING id""",
        (vehicle_id, [t.value for t in types]),
    )
    return [r["id"] for r in cur.fetchall()]


def _violation_started_at(cur, vehicle_id: str):
    """Timestamp of the first reading of the current uninterrupted out-of-range streak."""
    cur.execute(
        """SELECT min(recorded_at) AS started FROM telemetry
           WHERE vehicle_id = %s
             AND recorded_at > COALESCE((SELECT max(recorded_at) FROM telemetry
                                         WHERE vehicle_id = %s AND temperature BETWEEN %s AND %s),
                                        '-infinity'::timestamptz)""",
        (vehicle_id, vehicle_id, settings.temp_min, settings.temp_max),
    )
    return cur.fetchone()["started"]


def ingest_reading(conn, r: TelemetryIn) -> dict:
    s = settings
    cur = conn.cursor()

    cur.execute("SELECT connection_status FROM vehicle_status WHERE vehicle_id = %s FOR UPDATE", (r.vehicle_id,))
    prev = cur.fetchone()
    if prev is None:
        raise VehicleNotFound(r.vehicle_id)

    cur.execute(
        """INSERT INTO telemetry (vehicle_id, temperature, latitude, longitude, speed, humidity, vehicle_state, recorded_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (r.vehicle_id, r.temperature, r.latitude, r.longitude, r.speed, r.humidity, r.status, r.recorded_at),
    )

    state = classify_temperature(r.temperature)
    cur.execute(
        """UPDATE vehicle_status
           SET current_temperature = %s, current_latitude = %s, current_longitude = %s,
               current_speed = %s, connection_status = 'ONLINE', compliance_status = %s, last_seen = now()
           WHERE vehicle_id = %s""",
        (r.temperature, r.latitude, r.longitude, r.speed, state.value, r.vehicle_id),
    )

    opened: list[int] = []
    resolved: list[int] = []

    if prev["connection_status"] == "OFFLINE":
        resolved += resolve_alerts(cur, r.vehicle_id, [AlertType.VEHICLE_OFFLINE])

    if state == ComplianceStatus.NORMAL:
        recovered = resolve_alerts(cur, r.vehicle_id,
                                   [AlertType.HIGH_TEMPERATURE, AlertType.LOW_TEMPERATURE, AlertType.PROLONGED_VIOLATION])
        if recovered:
            resolved += recovered
            cur.execute(
                """INSERT INTO alerts (vehicle_id, alert_type, temperature, severity, message, status, resolved_at)
                   VALUES (%s, 'RECOVERY', %s, 'INFO', %s, 'RESOLVED', now()) RETURNING id""",
                (r.vehicle_id, r.temperature,
                 f"{r.vehicle_id} recovered: {r.temperature:.1f}C is back within {s.temp_min:.0f}-{s.temp_max:.0f}C"),
            )
            opened.append(cur.fetchone()["id"])
    else:
        if state == ComplianceStatus.CRITICAL:
            this_type, other, sev = AlertType.HIGH_TEMPERATURE, AlertType.LOW_TEMPERATURE, Severity.CRITICAL
            msg = f"{r.vehicle_id} temperature {r.temperature:.1f}C is above the {s.temp_max:.0f}C limit"
        else:
            this_type, other, sev = AlertType.LOW_TEMPERATURE, AlertType.HIGH_TEMPERATURE, Severity.WARNING
            msg = f"{r.vehicle_id} temperature {r.temperature:.1f}C is below the {s.temp_min:.0f}C limit"
        resolved += resolve_alerts(cur, r.vehicle_id, [other])
        alert_id = open_alert(cur, r.vehicle_id, this_type, sev, r.temperature, msg)
        if alert_id:
            opened.append(alert_id)

        started = _violation_started_at(cur, r.vehicle_id)
        if started and (r.recorded_at - started).total_seconds() >= s.prolonged_seconds:
            pid = open_alert(cur, r.vehicle_id, AlertType.PROLONGED_VIOLATION, Severity.CRITICAL, r.temperature,
                             f"{r.vehicle_id} has been outside {s.temp_min:.0f}-{s.temp_max:.0f}C "
                             f"for more than {s.prolonged_seconds // 60} minutes")
            if pid:
                opened.append(pid)

    return {"vehicle_id": r.vehicle_id, "compliance_status": state.value,
            "alerts_opened": opened, "alerts_resolved": resolved}


def mark_offline_vehicles(conn) -> list[str]:
    """Flip silent vehicles to OFFLINE and raise one VEHICLE_OFFLINE alert each."""
    cur = conn.cursor()
    cur.execute(
        """UPDATE vehicle_status SET connection_status = 'OFFLINE'
           WHERE connection_status = 'ONLINE'
             AND last_seen < now() - (%s * interval '1 second')
           RETURNING vehicle_id, current_temperature""",
        (settings.offline_after_seconds,),
    )
    rows = cur.fetchall()
    for row in rows:
        open_alert(cur, row["vehicle_id"], AlertType.VEHICLE_OFFLINE, Severity.WARNING, row["current_temperature"],
                   f"{row['vehicle_id']} has sent no telemetry for {settings.offline_after_seconds // 60} minutes")
    return [r["vehicle_id"] for r in rows]


class OfflineMonitor(threading.Thread):
    """Background thread that periodically runs mark_offline_vehicles()."""

    def __init__(self):
        super().__init__(daemon=True, name="offline-monitor")
        self._stop_event = threading.Event()

    def run(self):
        log.info("Offline monitor started (threshold %ss, every %ss)",
                 settings.offline_after_seconds, settings.offline_check_interval)
        while not self._stop_event.wait(settings.offline_check_interval):
            try:
                with get_conn() as conn:
                    mark_offline_vehicles(conn)
            except Exception:  # keep the thread alive no matter what
                log.exception("Offline monitor iteration failed")

    def stop(self):
        self._stop_event.set()
