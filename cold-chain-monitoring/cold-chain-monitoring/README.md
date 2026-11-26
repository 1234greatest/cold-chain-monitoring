# Cold Chain Fleet Monitoring
**Interactive Grafana & TimescaleDB Dashboard for Cold Chain Fleet Compliance**

Five simulated refrigerated vehicles stream GPS + temperature to a FastAPI backend, which stores everything in
TimescaleDB and raises compliance alerts. Grafana reads TimescaleDB directly and shows a live fleet dashboard
(Rapido-style black / yellow theme).

```
Python Simulator ──HTTP POST /telemetry──▶ FastAPI ──SQL──▶ TimescaleDB ◀──SQL── Grafana ──▶ Alerts
 (5 vehicles, 5 s)                     validate + alert      hypertable        dashboard +       (webhook;
                                          engine                               alert rules       e-mail optional)
```

## 1. Quick start (Windows)
1. Install **Docker Desktop** and start it.
2. Double-click **`start.bat`**.
   It creates `.env`, builds and starts TimescaleDB + API + Grafana, waits until they are ready, opens the dashboard
   in your browser and opens a second console running the **simulator**.
3. Log in to Grafana at <http://localhost:3000> with `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` from `.env`
   (defaults in `.env.example` are placeholders - change them).

| URL | What |
|---|---|
| http://localhost:3000/d/cold-chain-fleet | Dashboard |
| http://localhost:8000/docs | Swagger API docs |
| localhost:5432 | TimescaleDB (credentials in `.env`) |

Other scripts: `stop.bat` (keep data) · `reset.bat` (wipe all data) · `run_simulator.bat [--demo]` · `run_tests.bat`.

## 2. How the components communicate
1. **Simulator** (`simulator/`) builds a reading per vehicle every 5 s (smooth temperature model + GPS moving along
   real Harare waypoints) and `POST`s it to `http://backend:8000/telemetry`. API failures are logged, never fatal.
2. **FastAPI** (`backend/`) validates with Pydantic, then in **one transaction** stores the reading, updates
   `vehicle_status`, and opens/resolves alerts (`backend/alert_engine.py`). A background thread marks vehicles
   **OFFLINE** after 5 minutes of silence and raises an offline alert.
3. **TimescaleDB** holds `vehicles`, `telemetry` (hypertable on `recorded_at`), `alerts`, `vehicle_status`, plus the
   view `v_fleet_status`. Schema is created automatically on first start from `database/schema.sql` + `seed.sql`.
4. **Grafana** talks straight to TimescaleDB (provisioned data source `cold-chain-tsdb`). Every panel is a SQL
   query - nothing is hardcoded. Dashboard, data source and alert rules are provisioned from files.
5. **Grafana alert rules** evaluate every 10 s and notify the default contact point (a webhook to the backend,
   which logs it). The *alert records shown in the dashboard table* are written by the backend engine, so they
   exist even if Grafana is down.

### Business rules
| Condition | Status | Alert | Severity |
|---|---|---|---|
| > 8 °C | CRITICAL | HIGH_TEMPERATURE | Critical |
| < 2 °C | WARNING | LOW_TEMPERATURE | Warning |
| No data for 5 min | OFFLINE | VEHICLE_OFFLINE | Warning |
| Outside 2-8 °C for 5 min | CRITICAL | PROLONGED_VIOLATION | Critical |
| Back in range | NORMAL | RECOVERY (alerts auto-resolved) | Info |

Limits are env-configurable for the backend (`TEMP_MIN_C`, `TEMP_MAX_C`, ...). The Grafana SQL and alert rules use
2 / 8 / 5 min literally - if you change the limits, also edit `grafana/build_dashboard.py` and `grafana/alerts/alert-rules.yml`.

## 3. Presentation demo
In the simulator console type:

| Command | Effect |
|---|---|
| `high VH002` | VH002 climbs to 12 °C → red marker, critical alert (~10 s) |
| `low VH003` | VH003 drops to -2 °C → warning alert |
| `offline VH004` | VH004 goes silent → OFFLINE alert after 5 min |
| `recover VH002` / `recover all` | back to normal, alerts resolved, RECOVERY logged |
| `online VH004`, `status`, `help`, `quit` | |

`run_simulator.bat --demo` runs this whole sequence automatically. Use the **Vehicle** and **Alert severity**
dropdowns, the time picker and the refresh picker (5 s default) at the top of the dashboard.

To see the offline alert quickly, set `OFFLINE_AFTER_SECONDS=60` in `.env` and run `docker compose up -d`.

## 4. Dashboard contents
KPI cards (Total / Active / Average temperature / Critical) · Fleet GPS map (green/yellow/red/grey markers with
vehicle ID, temperature, speed) · Temperature trend per vehicle with 2 °C / 8 °C threshold lines and red violation
dots · Vehicle status table · Recent alerts table · Violations by vehicle · Average temperature per vehicle ·
Availability % · Compliance % · Alerts today · Historical min/avg/max analysis · Per-vehicle GPS track and speed/humidity.

To regenerate the JSON after editing: `python grafana/build_dashboard.py`.

## 5. Alert notifications
* **Works out of the box:** a webhook contact point posts to the backend (`/alerts/grafana-webhook`, visible with
  `docker compose logs backend`). No credentials needed. This is *not* e-mail.
* **E-mail is NOT configured** until you supply SMTP credentials:
  1. In `.env` set `GF_SMTP_ENABLED=true`, `GF_SMTP_HOST` (e.g. `smtp.gmail.com:587`), `GF_SMTP_USER`,
     `GF_SMTP_PASSWORD` (a Gmail *app password*), `GF_SMTP_FROM_ADDRESS`, `ALERT_EMAIL_TO`.
  2. Rename `grafana/alerts/contact-point-email.yml.example` → `contact-point-email.yml`.
  3. In `grafana/alerts/notification-policy.yml` change `receiver:` to `cold-chain-email`.
  4. `docker compose up -d --force-recreate grafana`, then use *Alerting → Contact points → Test*.

## 6. Tests
`run_tests.bat` (or `docker compose exec backend python -m pytest tests -v`).
`tests/test_telemetry.py` - classification, schema validation, simulator models, ingestion (Test 1).
`tests/test_alerts.py` - high (Test 2), low (Test 3), recovery (Test 5), duplicate suppression, 5-minute prolonged
violation, manual resolve. Integration tests use throw-away vehicles and delete them afterwards.
**Test 4 (offline)** is a manual demo (needs a real wait, see section 3).

## 7. Optional MQTT
`docker compose --profile mqtt up -d mosquitto` starts a Mosquitto broker on port 1883. **It is not wired to the
backend** - the simulator uses HTTP. It is provided as the starting point for an MQTT extension.

## 8. Project layout
```
backend/      FastAPI app (main, database, models, schemas, alert_engine, routes/)
simulator/    vehicle_simulator.py, gps_generator.py, temperature_generator.py
database/     schema.sql, seed.sql
grafana/      provisioning/, dashboards/cold_chain_dashboard.json, alerts/, build_dashboard.py
tests/        pytest suite
start.bat  stop.bat  reset.bat  run_simulator.bat  run_tests.bat
```
Adding a vehicle later: `POST /vehicles` (Swagger) - it appears in the dashboard and dropdown automatically.
To make the simulator drive it, add an entry to `FLEET` in `simulator/vehicle_simulator.py`.

## 9. Troubleshooting
* *Dashboard empty / "No data"*: check the simulator window is running; `docker compose logs backend`.
* *Port 3000/8000/5432 in use*: stop the other program or edit the `ports:` in `docker-compose.yml`.
* *Changed DB password after first start*: run `reset.bat` (the DB keeps the old password in its volume).
* *Map is blank*: the dark basemap tiles need internet access.
