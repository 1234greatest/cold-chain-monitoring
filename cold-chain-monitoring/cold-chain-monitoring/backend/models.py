"""Domain constants, enums and the temperature-classification rules."""
import os
from dataclasses import dataclass
from enum import Enum


class AlertType(str, Enum):
    HIGH_TEMPERATURE = "HIGH_TEMPERATURE"
    LOW_TEMPERATURE = "LOW_TEMPERATURE"
    VEHICLE_OFFLINE = "VEHICLE_OFFLINE"
    PROLONGED_VIOLATION = "PROLONGED_VIOLATION"
    RECOVERY = "RECOVERY"


class Severity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertStatus(str, Enum):
    ACTIVE = "ACTIVE"
    RESOLVED = "RESOLVED"


class ConnectionStatus(str, Enum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"


class ComplianceStatus(str, Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class Settings:
    temp_min: float = 2.0
    temp_max: float = 8.0
    offline_after_seconds: int = 300
    prolonged_seconds: int = 300
    offline_check_interval: int = 15


def load_settings() -> Settings:
    return Settings(
        temp_min=float(os.getenv("TEMP_MIN_C", "2")),
        temp_max=float(os.getenv("TEMP_MAX_C", "8")),
        offline_after_seconds=int(os.getenv("OFFLINE_AFTER_SECONDS", "300")),
        prolonged_seconds=int(os.getenv("PROLONGED_VIOLATION_SECONDS", "300")),
        offline_check_interval=int(os.getenv("OFFLINE_CHECK_INTERVAL_SECONDS", "15")),
    )


settings = load_settings()


def classify_temperature(temp: float, s: Settings = settings) -> ComplianceStatus:
    """Above max -> CRITICAL, below min -> WARNING, otherwise NORMAL."""
    if temp > s.temp_max:
        return ComplianceStatus.CRITICAL
    if temp < s.temp_min:
        return ComplianceStatus.WARNING
    return ComplianceStatus.NORMAL
