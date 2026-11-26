"""
Cold-chain telemetry simulator.

Sends one reading per vehicle every N seconds (default 5) to the FastAPI backend and
lets you inject faults live from the console for presentations.

    python -m simulator.vehicle_simulator --api-url http://localhost:8000
    python -m simulator.vehicle_simulator --demo        # scripted high/low/offline/recover show
"""
import argparse
import os
import random
import sys
import threading
import time
from datetime import datetime, timezone

import requests

from simulator.gps_generator import DEFAULT_ROUTE, ROUTES, GPSTracker
from simulator.temperature_generator import TemperatureModel

FLEET = [
    {"vehicle_id": "VH001", "registration_number": "AAB1234", "driver_name": "John Moyo", "vehicle_type": "Refrigerated Truck - Vaccines", "setpoint": 4.5},
    {"vehicle_id": "VH002", "registration_number": "AAB5678", "driver_name": "Peter Banda", "vehicle_type": "Refrigerated Van - Dairy", "setpoint": 5.0},
    {"vehicle_id": "VH003", "registration_number": "AAB9012", "driver_name": "Daniel Ndlovu", "vehicle_type": "Refrigerated Truck - Medicines", "setpoint": 5.5},
    {"vehicle_id": "VH004", "registration_number": "AAB3456", "driver_name": "James Dube", "vehicle_type": "Freezer Truck - Meat", "setpoint": 4.0},
    {"vehicle_id": "VH005", "registration_number": "AAB7890", "driver_name": "Michael Sibanda", "vehicle_type": "Freezer Van - Frozen Foods", "setpoint": 5.0},
]

HELP = """
 Live controls (type a command + Enter):
   high <VH00x|all> [temp]   force a HIGH temperature event   (default 12 C)
   low <VH00x|all> [temp]    force a LOW temperature event    (default -2 C)
   offline <VH00x>           stop sending telemetry (simulates lost connection)
   online <VH00x>            resume telemetry
   recover <VH00x|all>       return to normal temperature and bring online
   status                    show every vehicle's current state
   help | quit
"""

DEMO_SCRIPT = [  # (seconds after start, command)
    (30, "high VH002"), (60, "low VH003"), (75, "offline VH004"),
    (120, "recover VH002"), (140, "recover VH003"), (400, "online VH004"),
]


class SimVehicle:
    def __init__(self, info: dict):
        self.info = info
        self.id = info["vehicle_id"]
        self.temp = TemperatureModel(info.get("setpoint", 5.0))
        self.gps = GPSTracker(ROUTES.get(self.id, DEFAULT_ROUTE))
        self.speed = random.uniform(35, 55)
        self.online = True

    def next_reading(self, dt: float) -> dict:
        self.speed = min(max(self.speed + random.gauss(0, 4), 25), 70)
        lat, lon = self.gps.step(self.speed, dt)
        return {
            "vehicle_id": self.id,
            "temperature": self.temp.step(),
            "latitude": lat,
            "longitude": lon,
            "speed": round(self.speed, 1),
            "humidity": self.temp.humidity_step(),
            "status": "MOVING",
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }


class Simulator:
    def __init__(self, api_url: str, interval: float):
        self.api = api_url.rstrip("/")
        self.interval = interval
        self.http = requests.Session()
        self.vehicles = {v["vehicle_id"]: SimVehicle(v) for v in FLEET}
        self.lock = threading.Lock()
        self.running = True

    # ---------------------------------------------------------- registration
    def register_vehicles(self) -> None:
        """Make sure every simulated vehicle exists in the database (waits for the API)."""
        for attempt in range(60):
            try:
                self.http.get(f"{self.api}/health", timeout=3).raise_for_status()
                break
            except requests.RequestException:
                print(f"Waiting for API at {self.api} ... ({attempt + 1})")
                time.sleep(2)
        for v in self.vehicles.values():
            try:
                if self.http.get(f"{self.api}/vehicles/{v.id}", timeout=5).status_code == 404:
                    body = {k: v.info[k] for k in ("vehicle_id", "registration_number", "driver_name", "vehicle_type")}
                    self.http.post(f"{self.api}/vehicles", json=body, timeout=5).raise_for_status()
                    print(f"Registered new vehicle {v.id}")
            except requests.RequestException as exc:
                print(f"[warn] could not verify vehicle {v.id}: {exc}")

    # ------------------------------------------------------------- commands
    def _targets(self, arg: str):
        if arg.lower() == "all":
            return list(self.vehicles.values())
        v = self.vehicles.get(arg.upper())
        return [v] if v else []

    def command(self, line: str) -> None:
        parts = line.strip().split()
        if not parts:
            return
        cmd, args = parts[0].lower(), parts[1:]
        if cmd in ("help", "?"):
            print(HELP)
        elif cmd in ("quit", "exit", "q"):
            self.running = False
        elif cmd == "status":
            with self.lock:
                for v in self.vehicles.values():
                    print(f"  {v.id}: mode={v.temp.mode:<6} temp={v.temp.temp:5.1f}C {'ONLINE' if v.online else 'OFFLINE (silent)'}")
        elif cmd in ("high", "h", "low", "l", "offline", "o", "online", "recover", "r"):
            if not args:
                print("  usage: <command> <VH00x|all>")
                return
            targets = self._targets(args[0])
            if not targets:
                print(f"  unknown vehicle '{args[0]}'")
                return
            temp = float(args[1]) if len(args) > 1 and cmd in ("high", "h", "low", "l") else None
            with self.lock:
                for v in targets:
                    if cmd in ("high", "h"):
                        v.temp.set_mode("high", temp)
                    elif cmd in ("low", "l"):
                        v.temp.set_mode("low", temp)
                    elif cmd in ("offline", "o"):
                        v.online = False
                    elif cmd == "online":
                        v.online = True
                    else:  # recover
                        v.temp.set_mode("normal")
                        v.online = True
                    print(f"  >> {cmd.upper()} applied to {v.id}")
        else:
            print(f"  unknown command '{cmd}' - type help")

    def _input_loop(self) -> None:
        while self.running:
            try:
                self.command(input())
            except EOFError:      # no interactive console (e.g. run as a service)
                return
            except ValueError as exc:
                print(f"  bad value: {exc}")

    def _demo_loop(self) -> None:
        start = time.time()
        for delay, cmd in DEMO_SCRIPT:
            while self.running and time.time() - start < delay:
                time.sleep(0.5)
            if not self.running:
                return
            print(f"\n[DEMO] t+{delay}s -> {cmd}")
            self.command(cmd)

    # ----------------------------------------------------------------- loop
    def send(self, reading: dict) -> str:
        try:
            r = self.http.post(f"{self.api}/telemetry", json=reading, timeout=5)
            if r.status_code == 201:
                return f"HTTP 201 [{r.json()['compliance_status']}]"
            return f"HTTP {r.status_code} {r.text[:80]}"
        except requests.RequestException as exc:   # never crash on connection problems
            return f"API ERROR ({type(exc).__name__}) - will retry"

    def run(self, demo: bool) -> None:
        print(f"\n=== Cold Chain Simulator -> {self.api} every {self.interval:g}s (Ctrl+C to stop) ===")
        print(HELP)
        threading.Thread(target=self._input_loop, daemon=True).start()
        if demo:
            print("[DEMO] scripted scenario enabled")
            threading.Thread(target=self._demo_loop, daemon=True).start()
        try:
            while self.running:
                t0 = time.time()
                with self.lock:
                    batch = [(v, v.next_reading(self.interval)) for v in self.vehicles.values()]
                for v, reading in batch:
                    if not v.online:
                        print(f"{datetime.now():%H:%M:%S} {v.id} | OFFLINE - no data sent")
                        continue
                    result = self.send(reading)
                    print(f"{datetime.now():%H:%M:%S} {v.id} | {reading['temperature']:6.2f} C | "
                          f"lat {reading['latitude']:.5f} lon {reading['longitude']:.5f} | "
                          f"{reading['speed']:4.1f} km/h | hum {reading['humidity']:4.1f}% | {result}")
                time.sleep(max(0.0, self.interval - (time.time() - t0)))
        except KeyboardInterrupt:
            pass
        print("\nSimulator stopped.")


def main() -> None:
    p = argparse.ArgumentParser(description="Cold chain telemetry simulator")
    p.add_argument("--api-url", default=os.getenv("API_URL", "http://localhost:8000"))
    p.add_argument("--interval", type=float, default=float(os.getenv("SIM_INTERVAL_SECONDS", "5")))
    p.add_argument("--demo", action="store_true", help="run a scripted high/low/offline/recovery scenario")
    args = p.parse_args()
    sim = Simulator(args.api_url, args.interval)
    sim.register_vehicles()
    sim.run(args.demo)


if __name__ == "__main__":
    sys.exit(main())
