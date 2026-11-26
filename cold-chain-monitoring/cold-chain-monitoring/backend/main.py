"""Cold Chain Fleet Monitoring - FastAPI application entry point."""
import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from backend import database
from backend.alert_engine import OfflineMonitor, VehicleNotFound
from backend.routes import alerts, dashboard, telemetry, vehicles

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
log = logging.getLogger("coldchain.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_pool()
    monitor = OfflineMonitor()
    monitor.start()
    yield
    monitor.stop()
    database.close_pool()


app = FastAPI(
    title="Cold Chain Fleet Monitoring API",
    description="Ingests GPS + temperature telemetry, stores it in TimescaleDB and manages compliance alerts. "
                "Grafana reads TimescaleDB directly for dashboards.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(vehicles.router)
app.include_router(telemetry.router)
app.include_router(alerts.router)
app.include_router(dashboard.router)


@app.exception_handler(VehicleNotFound)
async def vehicle_not_found(_: Request, exc: VehicleNotFound):
    return JSONResponse(status_code=404, content={"detail": f"Vehicle '{exc}' is not registered"})


@app.exception_handler(psycopg.errors.CheckViolation)
async def check_violation(_: Request, exc: Exception):
    return JSONResponse(status_code=422, content={"detail": f"Database constraint violated: {exc}"})


@app.exception_handler(psycopg.OperationalError)
async def db_down(_: Request, exc: Exception):
    log.error("Database unavailable: %s", exc)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


@app.get("/health", tags=["system"])
def health():
    with database.get_conn() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}
