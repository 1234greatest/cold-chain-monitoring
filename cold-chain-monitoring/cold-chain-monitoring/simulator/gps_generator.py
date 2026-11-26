"""Moves a vehicle along a loop of real Harare waypoints at a given speed."""
import math
import random

EARTH_RADIUS_M = 6_371_000

# Named waypoints (lat, lon) around Harare, Zimbabwe
CBD = (-17.8292, 31.0522)
AVONDALE = (-17.8000, 31.0350)
BORROWDALE = (-17.7600, 31.0900)
MBARE = (-17.8550, 31.0400)
BELVEDERE = (-17.8400, 30.9900)
HIGHFIELD = (-17.8800, 31.0150)
MSASA = (-17.8350, 31.1200)
EASTLEA = (-17.8200, 31.0700)
MT_PLEASANT = (-17.7750, 31.0450)
HATFIELD = (-17.8700, 31.0900)

ROUTES = {
    "VH001": [CBD, AVONDALE, MT_PLEASANT, BORROWDALE, EASTLEA],
    "VH002": [MBARE, CBD, EASTLEA, MSASA, HATFIELD],
    "VH003": [BELVEDERE, AVONDALE, CBD, HIGHFIELD],
    "VH004": [HIGHFIELD, MBARE, HATFIELD, MSASA],
    "VH005": [MT_PLEASANT, BORROWDALE, MSASA, EASTLEA, AVONDALE],
}
# Used for vehicles added later that have no predefined route
DEFAULT_ROUTE = [CBD, EASTLEA, HATFIELD, MBARE]


def haversine_m(a, b) -> float:
    """Great-circle distance in metres between two (lat, lon) points."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


class GPSTracker:
    def __init__(self, route, rng: random.Random | None = None):
        self.route = list(route)
        self.rng = rng or random.Random()
        self.lat, self.lon = self.route[0]
        self.target_idx = 1 % len(self.route)

    def step(self, speed_kmh: float, dt_seconds: float):
        """Advance along the route; returns the new (lat, lon) with tiny GPS jitter."""
        remaining_m = speed_kmh / 3.6 * dt_seconds
        for _ in range(10):  # guard against zero-length legs
            if remaining_m <= 0:
                break
            target = self.route[self.target_idx]
            leg = haversine_m((self.lat, self.lon), target)
            if leg <= remaining_m:
                self.lat, self.lon = target
                remaining_m -= leg
                self.target_idx = (self.target_idx + 1) % len(self.route)
            else:
                f = remaining_m / leg
                self.lat += (target[0] - self.lat) * f
                self.lon += (target[1] - self.lon) * f
                remaining_m = 0
        return (round(self.lat + self.rng.uniform(-1e-5, 1e-5), 6),
                round(self.lon + self.rng.uniform(-1e-5, 1e-5), 6))
