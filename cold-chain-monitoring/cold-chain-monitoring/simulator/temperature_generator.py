"""Smooth, realistic reefer-unit temperature model with injectable fault modes."""
import random


class TemperatureModel:
    def __init__(self, setpoint: float = 5.0, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.setpoint = setpoint
        self.mode = "normal"
        self.target = setpoint
        self.temp = setpoint + self.rng.uniform(-0.5, 0.5)
        self.humidity = self.rng.uniform(55, 65)

    def set_mode(self, mode: str, target: float | None = None) -> None:
        """mode: 'normal' | 'high' | 'low'. Optional explicit target temperature."""
        self.mode = mode
        if mode == "high":
            self.target = target if target is not None else 12.0
        elif mode == "low":
            self.target = target if target is not None else -2.0
        else:
            self.target = self.setpoint

    def step(self) -> float:
        # Move quickly while far from target (fault / recovery), gently when settled.
        far = abs(self.temp - self.target) > 1.5
        rate = 0.35 if far else 0.15
        noise = self.rng.gauss(0, 0.25 if self.mode != "normal" else 0.12)
        self.temp += (self.target - self.temp) * rate + noise
        if self.mode == "normal" and abs(self.temp - self.target) < 2:
            # healthy reefer stays safely inside the 2-8C band
            self.temp = min(max(self.temp, self.target - 2), self.target + 2)
        return round(self.temp, 2)

    def humidity_step(self) -> float:
        self.humidity += self.rng.gauss(0, 0.6) + (60 - self.humidity) * 0.05
        self.humidity = min(max(self.humidity, 40), 85)
        return round(self.humidity, 1)
