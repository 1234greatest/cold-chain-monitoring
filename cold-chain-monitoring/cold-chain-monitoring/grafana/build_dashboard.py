"""Generates dashboards/cold_chain_dashboard.json (run: python grafana/build_dashboard.py).
Every panel is a SQL query against TimescaleDB - no hardcoded values."""
import json, os

# ---- Rapido palette -------------------------------------------------------
YELLOW, BLACK, WHITE = "#F9C935", "#000000", "#FFFFFF"
LIGHT_Y, PALE_Y, CHARCOAL, GREY_D, GREY_M = "#FFF4CC", "#FFF9E8", "#1A1A1A", "#333333", "#777777"
GREEN, RED, BLUE, PURPLE = "#16A34A", "#DC2626", "#3B82F6", "#A855F7"

DS = {"type": "grafana-postgresql-datasource", "uid": "cold-chain-tsdb"}
_id = [0]


def nid():
    _id[0] += 1
    return _id[0]


def grid(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def target(sql, fmt="table", ref="A"):
    return {"datasource": DS, "editorMode": "code", "format": fmt, "rawQuery": True, "rawSql": sql, "refId": ref}


def steps(*pairs):
    """steps((None,color),(2,color)...) -> thresholds block"""
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for v, c in pairs]}


def panel(ptype, title, g, targets, defaults=None, overrides=None, options=None, desc=""):
    return {"id": nid(), "type": ptype, "title": title, "description": desc, "datasource": DS,
            "gridPos": g, "targets": targets,
            "fieldConfig": {"defaults": defaults or {}, "overrides": overrides or []},
            "options": options or {}}


def row(title, y):
    return {"id": nid(), "type": "row", "title": title, "collapsed": False, "gridPos": grid(0, y, 24, 1), "panels": []}


def stat(title, g, sql, unit="none", th=None, decimals=0, desc=""):
    return panel("stat", title, g, [target(sql)],
                 {"unit": unit, "decimals": decimals, "color": {"mode": "thresholds"},
                  "thresholds": th or steps((None, GREEN))},
                 options={"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                          "colorMode": "background", "graphMode": "none", "justifyMode": "center",
                          "textMode": "value", "orientation": "auto",
                          "text": {"valueSize": 44, "titleSize": 16}}, desc=desc)


def status_mappings():
    return [{"type": "value", "options": {
        "NORMAL": {"color": GREEN, "index": 0, "text": "NORMAL"},
        "WARNING": {"color": YELLOW, "index": 1, "text": "WARNING"},
        "CRITICAL": {"color": RED, "index": 2, "text": "CRITICAL"},
        "OFFLINE": {"color": GREY_M, "index": 3, "text": "OFFLINE"},
        "INFO": {"color": BLUE, "index": 4, "text": "INFO"}}}]


def ov(name, props):
    return {"matcher": {"id": "byName", "options": name}, "properties": [{"id": k, "value": v} for k, v in props]}


def color_cell(): return ("custom.cellOptions", {"type": "color-background", "mode": "basic"})


TEMP_TH = steps((None, YELLOW), (2, GREEN), (8.0001, RED))   # <2 yellow, 2-8 green, >8 red

# ---- templating -----------------------------------------------------------
templating = {"list": [
    {"name": "vehicle", "label": "Vehicle", "type": "query", "datasource": DS,
     "query": "SELECT vehicle_id FROM vehicles ORDER BY vehicle_id", "refresh": 1,
     "multi": True, "includeAll": True, "current": {"selected": True, "text": ["All"], "value": ["$__all"]},
     "options": [], "sort": 1},
    {"name": "severity", "label": "Alert severity", "type": "custom", "query": "CRITICAL,WARNING,INFO",
     "multi": True, "includeAll": True, "current": {"selected": True, "text": ["All"], "value": ["$__all"]},
     "options": []},
]}

P = []
# ---- header ----------------------------------------------------------------
header_html = (
    f'<div style="background:{BLACK};border-left:10px solid {YELLOW};border-radius:8px;padding:14px 26px;'
    f'display:flex;align-items:center;justify-content:space-between;font-family:Inter,Helvetica,Arial,sans-serif;">'
    f'<div><div style="color:{YELLOW};font-size:28px;font-weight:800;letter-spacing:.5px;">COLD CHAIN FLEET MONITORING</div>'
    f'<div style="color:{LIGHT_Y};font-size:14px;margin-top:2px;">Interactive Grafana Dashboard &ndash; Real-Time Fleet Compliance</div></div>'
    f'<div style="text-align:right;"><span style="background:{YELLOW};color:{BLACK};font-weight:700;padding:6px 14px;'
    f'border-radius:20px;font-size:13px;">Safe range 2&deg;C &ndash; 8&deg;C</span>'
    f'<div style="color:{GREY_M};font-size:11px;margin-top:6px;">GPS &bull; Temperature &bull; TimescaleDB &bull; Live alerts</div></div></div>')
hdr = panel("text", "", grid(0, 0, 24, 3), [], options={"mode": "html", "content": header_html})
hdr["transparent"] = True
hdr.pop("datasource")
P.append(hdr)

# ---- A: KPIs ----------------------------------------------------------------
P.append(row("Fleet Overview", 3))
P.append(stat("Total Vehicles", grid(0, 4, 6, 4), 'SELECT count(*) AS "Total Vehicles" FROM vehicles',
              th=steps((None, YELLOW)), desc="Registered vehicles"))
P.append(stat("Active Vehicles", grid(6, 4, 6, 4),
              "SELECT count(*) AS \"Active Vehicles\" FROM vehicle_status WHERE connection_status = 'ONLINE'",
              th=steps((None, RED), (1, GREEN)), desc="Vehicles currently sending telemetry"))
P.append(stat("Average Temperature", grid(12, 4, 6, 4),
              "SELECT round(avg(current_temperature), 1) AS \"Average Temperature\" FROM vehicle_status WHERE connection_status = 'ONLINE'",
              unit="celsius", decimals=1, th=TEMP_TH, desc="Average current temperature of active vehicles"))
P.append(stat("Critical Vehicles", grid(18, 4, 6, 4),
              "SELECT count(*) AS \"Critical Vehicles\" FROM vehicle_status WHERE compliance_status = 'CRITICAL' AND connection_status = 'ONLINE'",
              th=steps((None, GREEN), (1, RED)), desc="Vehicles currently above the 8C limit"))

# ---- B: map -----------------------------------------------------------------
map_sql = """SELECT vehicle_id AS "Vehicle", current_latitude AS latitude, current_longitude AS longitude,
       current_temperature AS "Temperature (C)", current_speed AS "Speed (km/h)",
       display_status AS "Status", status_code
FROM v_fleet_status
WHERE current_latitude IS NOT NULL AND vehicle_id IN ($vehicle)"""
marker_cfg = {"showLegend": False, "style": {
    "size": {"fixed": 14, "min": 14, "max": 14}, "color": {"field": "status_code", "fixed": GREEN},
    "opacity": 0.95, "symbol": {"mode": "fixed", "fixed": "img/icons/marker/circle.svg"},
    "text": {"field": "Vehicle", "fixed": "", "mode": "field"},
    "textConfig": {"fontSize": 13, "offsetX": 0, "offsetY": -16, "textAlign": "center", "textBaseline": "middle"}}}
P.append(panel("geomap", "Fleet GPS Map", grid(0, 8, 12, 13), [target(map_sql)],
    {"color": {"mode": "thresholds"}, "thresholds": steps((None, GREEN))},
    [ov("status_code", [("color", {"mode": "thresholds"}),
                        ("thresholds", steps((None, GREEN), (1, YELLOW), (2, RED), (3, GREY_M))),
                        ("custom.hideFrom", {"tooltip": True, "viz": False, "legend": False})])],
    {"view": {"id": "coords", "lat": -17.825, "lon": 31.05, "zoom": 11, "allLayers": True},
     "controls": {"showZoom": True, "mouseWheelZoom": True, "showAttribution": True, "showScale": True},
     "basemap": {"type": "carto", "name": "Basemap", "config": {"theme": "dark", "showLabels": True}},
     "layers": [{"type": "markers", "name": "Fleet", "tooltip": True, "config": marker_cfg,
                 "location": {"mode": "coords", "latitude": "latitude", "longitude": "longitude"}}],
     "tooltip": {"mode": "details"}},
    desc="Green = normal, yellow = warning, red = critical, grey = offline"))

# ---- C: temperature trend -----------------------------------------------------
trend_a = """SELECT $__timeGroupAlias(recorded_at, $__interval), vehicle_id AS metric, avg(temperature) AS value
FROM telemetry WHERE $__timeFilter(recorded_at) AND vehicle_id IN ($vehicle)
GROUP BY 1, 2 ORDER BY 1"""
trend_b = """SELECT $__timeGroupAlias(recorded_at, $__interval), 'Violation' AS metric,
       avg(temperature) FILTER (WHERE temperature > 8 OR temperature < 2) AS value
FROM telemetry WHERE $__timeFilter(recorded_at) AND vehicle_id IN ($vehicle)
GROUP BY 1 ORDER BY 1"""
veh_colors = {"VH001": GREEN, "VH002": RED, "VH003": BLUE, "VH004": YELLOW, "VH005": PURPLE}
trend_ov = [ov(v, [("color", {"mode": "fixed", "fixedColor": c})]) for v, c in veh_colors.items()]
trend_ov.append(ov("Violation", [("color", {"mode": "fixed", "fixedColor": RED}), ("custom.lineWidth", 0),
                                  ("custom.showPoints", "always"), ("custom.pointSize", 10),
                                  ("custom.fillOpacity", 0)]))
tr = panel("timeseries", "Temperature Trend (°C)", grid(12, 8, 12, 13),
    [target(trend_a, "time_series", "A"), target(trend_b, "time_series", "B")],
    {"unit": "celsius", "decimals": 1, "min": -5, "max": 16, "color": {"mode": "palette-classic"},
     "custom": {"drawStyle": "line", "lineWidth": 2, "lineInterpolation": "smooth", "fillOpacity": 0,
                "showPoints": "never", "spanNulls": True, "axisLabel": "Temperature (°C)",
                "thresholdsStyle": {"mode": "dashed+area"}},
     "thresholds": steps((None, YELLOW), (2, GREEN), (8, RED))},
    trend_ov,
    {"legend": {"displayMode": "table", "placement": "bottom", "calcs": ["lastNotNull", "max"], "showLegend": True},
     "tooltip": {"mode": "multi", "sort": "desc"}},
    desc="Dashed lines: 2°C (min) and 8°C (max). Red dots mark readings outside the safe range.")
tr["interval"] = "5s"
P.append(tr)

# ---- D/E: tables ----------------------------------------------------------------
P.append(row("Live Status & Alerts", 21))
vs_sql = """SELECT vehicle_id AS "Vehicle ID", current_temperature AS "Temperature", display_status AS "Status",
       current_speed AS "Speed", current_latitude AS "Latitude", current_longitude AS "Longitude", last_seen AS "Last Seen"
FROM v_fleet_status WHERE vehicle_id IN ($vehicle)
ORDER BY status_code DESC, current_temperature DESC NULLS LAST"""
tbl_opts = {"showHeader": True, "cellHeight": "md", "footer": {"show": False}}
P.append(panel("table", "Vehicle Status", grid(0, 22, 13, 9), [target(vs_sql)],
    {"custom": {"align": "center", "cellOptions": {"type": "auto"}, "inspect": False}},
    [ov("Temperature", [("unit", "celsius"), ("decimals", 1), ("thresholds", TEMP_TH),
                        ("color", {"mode": "thresholds"}), ("custom.cellOptions", {"type": "color-text"})]),
     ov("Status", [("mappings", status_mappings()), color_cell()]),
     ov("Speed", [("unit", "velocitykmh"), ("decimals", 0)]),
     ov("Latitude", [("decimals", 5)]), ov("Longitude", [("decimals", 5)]),
     ov("Last Seen", [("unit", "dateTimeFromNow")])],
    tbl_opts, desc="Latest state of each vehicle, worst first. Offline vehicles are shown in grey."))

al_sql = """SELECT created_at AS "Time", vehicle_id AS "Vehicle", alert_type AS "Alert Type",
       temperature AS "Temperature", severity AS "Severity", status AS "Status"
FROM alerts
WHERE (status = 'ACTIVE' OR $__timeFilter(created_at))
  AND vehicle_id IN ($vehicle) AND severity IN ($severity)
ORDER BY created_at DESC LIMIT 100"""
P.append(panel("table", "Recent Alerts", grid(13, 22, 11, 9), [target(al_sql)],
    {"custom": {"align": "center", "cellOptions": {"type": "auto"}, "inspect": False}},
    [ov("Time", [("unit", "dateTimeAsLocal"), ("custom.width", 160)]),
     ov("Temperature", [("unit", "celsius"), ("decimals", 1)]),
     ov("Severity", [("mappings", status_mappings()), color_cell()]),
     ov("Status", [("mappings", [{"type": "value", "options": {
         "ACTIVE": {"color": RED, "index": 0, "text": "ACTIVE"},
         "RESOLVED": {"color": GREEN, "index": 1, "text": "RESOLVED"}}}]), ("custom.cellOptions", {"type": "color-text"})])],
    {**tbl_opts, "sortBy": []}, desc="Newest first. Active alerts are always listed; resolved ones follow the time range."))

# ---- F: statistics ----------------------------------------------------------------
P.append(row("Compliance Statistics", 31))
viol_sql = """SELECT v.vehicle_id AS "Vehicle",
       count(t.id) FILTER (WHERE t.temperature > 8 OR t.temperature < 2) AS "Violations"
FROM vehicles v LEFT JOIN telemetry t ON t.vehicle_id = v.vehicle_id AND $__timeFilter(t.recorded_at)
GROUP BY v.vehicle_id ORDER BY v.vehicle_id"""
P.append(panel("barchart", "Temperature Violations by Vehicle", grid(0, 32, 6, 8), [target(viol_sql)],
    {"color": {"mode": "fixed", "fixedColor": RED}, "decimals": 0, "custom": {"fillOpacity": 85}},
    options={"xField": "Vehicle", "orientation": "vertical", "barWidth": 0.6, "showValue": "auto",
             "legend": {"showLegend": False}, "tooltip": {"mode": "single"}}))
avg_sql = """SELECT v.vehicle_id AS "Vehicle", round(avg(t.temperature), 2) AS "Average"
FROM vehicles v LEFT JOIN telemetry t ON t.vehicle_id = v.vehicle_id AND $__timeFilter(t.recorded_at)
GROUP BY v.vehicle_id ORDER BY v.vehicle_id"""
P.append(panel("bargauge", "Average Temperature per Vehicle", grid(6, 32, 6, 8), [target(avg_sql)],
    {"unit": "celsius", "decimals": 1, "min": -5, "max": 16, "color": {"mode": "thresholds"}, "thresholds": TEMP_TH},
    options={"displayMode": "gradient", "orientation": "horizontal", "showUnfilled": True,
             "reduceOptions": {"values": True, "calcs": [], "fields": "/^Average$/"}}))
P.append(panel("gauge", "Vehicle Availability", grid(12, 32, 4, 8),
    [target("""SELECT round(100.0 * count(*) FILTER (WHERE connection_status = 'ONLINE') / NULLIF(count(*), 0), 1) AS "Availability" FROM vehicle_status""")],
    {"unit": "percent", "min": 0, "max": 100, "decimals": 0, "color": {"mode": "thresholds"},
     "thresholds": steps((None, RED), (50, YELLOW), (80, GREEN))},
    options={"showThresholdMarkers": True, "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}}))
P.append(panel("gauge", "Temperature Compliance", grid(16, 32, 4, 8),
    [target("""SELECT round(100.0 * count(*) FILTER (WHERE temperature BETWEEN 2 AND 8) / NULLIF(count(*), 0), 1) AS "Compliance"
FROM telemetry WHERE $__timeFilter(recorded_at) AND vehicle_id IN ($vehicle)""")],
    {"unit": "percent", "min": 0, "max": 100, "decimals": 1, "color": {"mode": "thresholds"},
     "thresholds": steps((None, RED), (90, YELLOW), (98, GREEN))},
    options={"showThresholdMarkers": True, "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}},
    desc="Share of readings inside 2-8°C over the selected time range"))
P.append(stat("Total Alerts Today", grid(20, 32, 4, 8),
              "SELECT count(*) AS \"Alerts Today\" FROM alerts WHERE alert_type <> 'RECOVERY' AND created_at >= date_trunc('day', now())",
              th=steps((None, GREEN), (1, YELLOW), (10, RED))))

hist_sql = """SELECT $__timeGroupAlias(recorded_at, $__interval),
       min(temperature) AS "Min", avg(temperature) AS "Average", max(temperature) AS "Max"
FROM telemetry WHERE $__timeFilter(recorded_at) AND vehicle_id IN ($vehicle)
GROUP BY 1 ORDER BY 1"""
P.append(panel("timeseries", "Historical Temperature Analysis (min / average / max)", grid(0, 40, 24, 8),
    [target(hist_sql, "time_series")],
    {"unit": "celsius", "decimals": 1, "color": {"mode": "palette-classic"},
     "custom": {"drawStyle": "line", "lineWidth": 2, "fillOpacity": 12, "showPoints": "never",
                "lineInterpolation": "smooth", "thresholdsStyle": {"mode": "dashed"}},
     "thresholds": steps((None, GREY_M), (2, GREEN), (8, RED))},
    [ov("Min", [("color", {"mode": "fixed", "fixedColor": BLUE})]),
     ov("Average", [("color", {"mode": "fixed", "fixedColor": YELLOW})]),
     ov("Max", [("color", {"mode": "fixed", "fixedColor": RED})])],
    {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True}, "tooltip": {"mode": "multi"}},
    desc="Use the Vehicle dropdown and time picker to analyse any vehicle over any period."))

# ---- drill-down ------------------------------------------------------------------
P.append(row("Vehicle Drill-down (uses the Vehicle dropdown)", 48))
trk_sql = """SELECT recorded_at AS time, vehicle_id AS "Vehicle", latitude, longitude,
       temperature AS "Temperature", speed AS "Speed"
FROM telemetry WHERE $__timeFilter(recorded_at) AND vehicle_id IN ($vehicle)
ORDER BY recorded_at DESC LIMIT 1500"""
P.append(panel("geomap", "GPS Track (coloured by temperature)", grid(0, 49, 12, 10), [target(trk_sql)],
    {"color": {"mode": "thresholds"}, "thresholds": TEMP_TH},
    [ov("Temperature", [("color", {"mode": "thresholds"}), ("thresholds", TEMP_TH), ("unit", "celsius")])],
    {"view": {"id": "coords", "lat": -17.825, "lon": 31.05, "zoom": 11, "allLayers": True},
     "controls": {"showZoom": True, "mouseWheelZoom": True, "showAttribution": True},
     "basemap": {"type": "carto", "name": "Basemap", "config": {"theme": "dark", "showLabels": True}},
     "layers": [{"type": "markers", "name": "Track", "tooltip": True,
                 "config": {"showLegend": False, "style": {"size": {"fixed": 6, "min": 6, "max": 6},
                            "color": {"field": "Temperature", "fixed": GREEN}, "opacity": 0.8,
                            "symbol": {"mode": "fixed", "fixed": "img/icons/marker/circle.svg"}}},
                 "location": {"mode": "coords", "latitude": "latitude", "longitude": "longitude"}}],
     "tooltip": {"mode": "details"}}))
sp_sql = """SELECT $__timeGroupAlias(recorded_at, $__interval), vehicle_id || ' speed' AS metric, avg(speed) AS value
FROM telemetry WHERE $__timeFilter(recorded_at) AND vehicle_id IN ($vehicle) GROUP BY 1, 2 ORDER BY 1"""
hu_sql = """SELECT $__timeGroupAlias(recorded_at, $__interval), vehicle_id || ' humidity' AS metric, avg(humidity) AS value
FROM telemetry WHERE $__timeFilter(recorded_at) AND vehicle_id IN ($vehicle) GROUP BY 1, 2 ORDER BY 1"""
sp = panel("timeseries", "Speed & Humidity", grid(12, 49, 12, 10),
    [target(sp_sql, "time_series", "A"), target(hu_sql, "time_series", "B")],
    {"color": {"mode": "palette-classic"}, "custom": {"lineWidth": 2, "fillOpacity": 8, "showPoints": "never"}},
    [{"matcher": {"id": "byRegexp", "options": ".*speed"}, "properties": [{"id": "unit", "value": "velocitykmh"}]},
     {"matcher": {"id": "byRegexp", "options": ".*humidity"}, "properties": [{"id": "unit", "value": "humidity"},
                                                                          {"id": "custom.axisPlacement", "value": "right"}]}],
    {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True}, "tooltip": {"mode": "multi"}})
sp["interval"] = "5s"
P.append(sp)

dashboard = {
    "uid": "cold-chain-fleet", "title": "Cold Chain Fleet Monitoring",
    "description": "Interactive Grafana Dashboard - Real-Time Fleet Compliance",
    "tags": ["cold-chain", "fleet", "timescaledb"], "timezone": "browser", "editable": True,
    "graphTooltip": 1, "refresh": "5s", "schemaVersion": 39, "version": 1,
    "time": {"from": "now-30m", "to": "now"},
    "timepicker": {"refresh_intervals": ["5s", "10s", "30s", "1m", "5m"]},
    "templating": templating, "annotations": {"list": []}, "links": [], "panels": P,
}
out = os.path.join(os.path.dirname(__file__), "dashboards", "cold_chain_dashboard.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(dashboard, f, indent=2, ensure_ascii=False)
print("wrote", out, "-", len(P), "panels")
