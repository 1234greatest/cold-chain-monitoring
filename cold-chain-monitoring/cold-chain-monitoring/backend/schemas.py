"""Pydantic request/response schemas."""
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class VehicleCreate(BaseModel):
    vehicle_id: str = Field(..., min_length=2, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    registration_number: str = Field(..., min_length=3, max_length=20)
    driver_name: str = Field(..., min_length=2, max_length=100)
    vehicle_type: str = Field("Refrigerated Truck", max_length=50)


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    vehicle_id: str
    registration_number: str
    driver_name: str
    vehicle_type: str
    created_at: datetime
    current_temperature: Optional[float] = None
    current_latitude: Optional[float] = None
    current_longitude: Optional[float] = None
    current_speed: Optional[float] = None
    connection_status: Optional[str] = None
    compliance_status: Optional[str] = None
    last_seen: Optional[datetime] = None


class TelemetryIn(BaseModel):
    vehicle_id: str = Field(..., min_length=2, max_length=20)
    temperature: float = Field(..., ge=-60, le=100, description="Celsius")
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    speed: float = Field(0, ge=0, le=300, description="km/h")
    humidity: Optional[float] = Field(None, ge=0, le=100)
    status: str = Field("MOVING", max_length=20, description="Vehicle state, e.g. MOVING / IDLE")
    recorded_at: Optional[datetime] = Field(None, validate_default=True)

    @field_validator("recorded_at")
    @classmethod
    def _force_utc(cls, v: Optional[datetime]) -> datetime:
        if v is None:
            return datetime.now(timezone.utc)
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)


class TelemetryOut(BaseModel):
    id: int
    vehicle_id: str
    temperature: float
    latitude: float
    longitude: float
    speed: float
    humidity: Optional[float] = None
    vehicle_state: str
    recorded_at: datetime


class TelemetryAccepted(BaseModel):
    accepted: bool = True
    vehicle_id: str
    compliance_status: str
    alerts_opened: list[int] = []
    alerts_resolved: list[int] = []


class AlertOut(BaseModel):
    id: int
    vehicle_id: str
    alert_type: str
    temperature: Optional[float] = None
    severity: str
    message: str
    created_at: datetime
    resolved_at: Optional[datetime] = None
    status: str


class DashboardSummary(BaseModel):
    total_vehicles: int
    active_vehicles: int
    offline_vehicles: int
    critical_vehicles: int
    warning_vehicles: int
    average_temperature: Optional[float]
    availability_pct: Optional[float]
    alerts_today: int
    compliance_pct_24h: Optional[float]
