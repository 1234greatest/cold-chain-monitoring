-- =====================================================================
--  Cold Chain Fleet Monitoring - database schema (PostgreSQL + TimescaleDB)
--  Runs automatically on first start of the timescaledb container.
-- =====================================================================
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ---------------------------------------------------------------- vehicles
CREATE TABLE IF NOT EXISTS vehicles (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    vehicle_id          VARCHAR(20)  NOT NULL UNIQUE,
    registration_number VARCHAR(20)  NOT NULL UNIQUE,
    driver_name         VARCHAR(100) NOT NULL,
    vehicle_type        VARCHAR(50)  NOT NULL DEFAULT 'Refrigerated Truck',
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ------------------------------------------------------------- vehicle_status
-- One row per vehicle holding the latest known state (fast lookups for Grafana).
CREATE TABLE IF NOT EXISTS vehicle_status (
    vehicle_id          VARCHAR(20) PRIMARY KEY REFERENCES vehicles(vehicle_id) ON DELETE CASCADE,
    current_temperature NUMERIC(5,2),
    current_latitude    DOUBLE PRECISION CHECK (current_latitude  BETWEEN -90  AND 90),
    current_longitude   DOUBLE PRECISION CHECK (current_longitude BETWEEN -180 AND 180),
    current_speed       NUMERIC(5,1) CHECK (current_speed >= 0),
    connection_status   VARCHAR(10) NOT NULL DEFAULT 'OFFLINE' CHECK (connection_status IN ('ONLINE','OFFLINE')),
    compliance_status   VARCHAR(10) NOT NULL DEFAULT 'NORMAL'  CHECK (compliance_status IN ('NORMAL','WARNING','CRITICAL')),
    last_seen           TIMESTAMPTZ
);

-- Every new vehicle automatically gets a status row.
CREATE OR REPLACE FUNCTION trg_create_vehicle_status() RETURNS trigger AS $$
BEGIN
    INSERT INTO vehicle_status (vehicle_id) VALUES (NEW.vehicle_id) ON CONFLICT DO NOTHING;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS vehicles_after_insert ON vehicles;
CREATE TRIGGER vehicles_after_insert AFTER INSERT ON vehicles
    FOR EACH ROW EXECUTE FUNCTION trg_create_vehicle_status();

-- --------------------------------------------------------------- telemetry
CREATE TABLE IF NOT EXISTS telemetry (
    id            BIGINT GENERATED ALWAYS AS IDENTITY,
    vehicle_id    VARCHAR(20)  NOT NULL REFERENCES vehicles(vehicle_id) ON DELETE CASCADE,
    temperature   NUMERIC(5,2) NOT NULL CHECK (temperature BETWEEN -60 AND 100),
    latitude      DOUBLE PRECISION NOT NULL CHECK (latitude  BETWEEN -90  AND 90),
    longitude     DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    speed         NUMERIC(5,1) NOT NULL DEFAULT 0 CHECK (speed >= 0),
    humidity      NUMERIC(5,2) CHECK (humidity BETWEEN 0 AND 100),
    vehicle_state VARCHAR(20)  NOT NULL DEFAULT 'MOVING',
    recorded_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (id, recorded_at)          -- hypertable PK must include the time column
);

SELECT create_hypertable('telemetry', 'recorded_at',
                         chunk_time_interval => INTERVAL '1 day',
                         if_not_exists => TRUE);

CREATE INDEX IF NOT EXISTS idx_telemetry_vehicle_time ON telemetry (vehicle_id, recorded_at DESC);

-- ------------------------------------------------------------------ alerts
CREATE TABLE IF NOT EXISTS alerts (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    vehicle_id  VARCHAR(20) NOT NULL REFERENCES vehicles(vehicle_id) ON DELETE CASCADE,
    alert_type  VARCHAR(30) NOT NULL CHECK (alert_type IN
                ('HIGH_TEMPERATURE','LOW_TEMPERATURE','VEHICLE_OFFLINE','PROLONGED_VIOLATION','RECOVERY')),
    temperature NUMERIC(5,2),
    severity    VARCHAR(10) NOT NULL CHECK (severity IN ('INFO','WARNING','CRITICAL')),
    message     TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    status      VARCHAR(10) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','RESOLVED')),
    CONSTRAINT chk_resolved_consistency CHECK (
        (status = 'ACTIVE' AND resolved_at IS NULL) OR (status = 'RESOLVED' AND resolved_at IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_vehicle ON alerts (vehicle_id, created_at DESC);
-- A vehicle can have at most one ACTIVE alert of each type (prevents duplicate spam).
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_alert ON alerts (vehicle_id, alert_type) WHERE status = 'ACTIVE';

-- ------------------------------------------------------------------- view
-- Single place that turns raw status columns into what the dashboard displays.
CREATE OR REPLACE VIEW v_fleet_status AS
SELECT v.vehicle_id,
       v.registration_number,
       v.driver_name,
       v.vehicle_type,
       s.current_temperature,
       s.current_latitude,
       s.current_longitude,
       s.current_speed,
       s.connection_status,
       s.compliance_status,
       s.last_seen,
       CASE WHEN s.connection_status = 'OFFLINE' THEN 'OFFLINE' ELSE s.compliance_status END AS display_status,
       CASE WHEN s.connection_status = 'OFFLINE' THEN 3
            WHEN s.compliance_status = 'CRITICAL' THEN 2
            WHEN s.compliance_status = 'WARNING'  THEN 1
            ELSE 0 END AS status_code
FROM vehicles v
JOIN vehicle_status s ON s.vehicle_id = v.vehicle_id;
