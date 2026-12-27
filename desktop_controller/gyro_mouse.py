"""Gyroscope-to-cursor engine with bias calibration, deadzone, smoothing, and clutch."""

from __future__ import annotations

import math

from desktop_controller.types import ActionType, AppConfig, ImuSample, InputAction


class GyroMouseEngine:
    """Converts controller IMU samples into smooth relative cursor deltas."""

    def __init__(self, config: AppConfig, calibration_samples: int = 35) -> None:
        self.config = config
        self._calibration_target = max(1, calibration_samples)
        self._bias: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._calibrating = True
        self._cal_samples: list[tuple[float, float, float]] = []
        self._ema_dx = 0.0
        self._ema_dy = 0.0

    @property
    def is_calibrating(self) -> bool:
        return self._calibrating

    @property
    def bias_dps(self) -> tuple[float, float, float]:
        return self._bias

    def start_calibration(self) -> None:
        """Reset bias and begin collecting stationary samples."""
        self._calibrating = True
        self._cal_samples.clear()
        self._ema_dx = 0.0
        self._ema_dy = 0.0

    def reset_smoothing(self) -> None:
        self._ema_dx = 0.0
        self._ema_dy = 0.0

    def _accumulate_calibration(self, samples: tuple[ImuSample, ...]) -> None:
        for s in samples:
            self._cal_samples.append(s.gyro_dps)
            if len(self._cal_samples) >= self._calibration_target:
                n = float(len(self._cal_samples))
                bx = sum(p[0] for p in self._cal_samples) / n
                by = sum(p[1] for p in self._cal_samples) / n
                bz = sum(p[2] for p in self._cal_samples) / n
                self._bias = (bx, by, bz)
                self._calibrating = False
                self._cal_samples.clear()
                break

    @staticmethod
    def _player_space_rates(
        gx: float, gy: float, gz: float, accel_g: tuple[float, float, float]
    ) -> tuple[float, float]:
        """Project gyro angular velocity onto gravity-aligned Player Space (yaw, pitch)."""
        ax, ay, az = accel_g
        amag = math.sqrt(ax * ax + ay * ay + az * az)
        if amag < 0.25 or amag > 2.5:
            # Fallback to local controller axes when accel is unavailable/unreliable
            return (-gz, -gy)

        # Normalize gravity vector (pointing "up" in controller frame)
        ux, uy, uz = ax / amag, ay / amag, az / amag
        # Yaw rate = rotation around gravity axis
        yaw = -(gx * ux + gy * uy + gz * uz)
        # Pitch rate = rotation around controller's lateral Y axis
        pitch = -gy
        return (yaw, pitch)

    def process(
        self,
        imu_samples: tuple[ImuSample, ...],
        dt: float,
        clutch_held: bool = False,
        precision_held: bool = False,
    ) -> InputAction | None:
        """Process IMU samples for one tick and return MOVE_DELTA if cursor should move."""
        if not imu_samples:
            return None

        if self._calibrating:
            self._accumulate_calibration(imu_samples)
            return None

        if clutch_held:
            self.reset_smoothing()
            return None

        # Average the 3 sub-samples in this 0x30 report
        n = float(len(imu_samples))
        bx, by, bz = self._bias
        gx = sum(s.gyro_dps[0] - bx for s in imu_samples) / n
        gy = sum(s.gyro_dps[1] - by for s in imu_samples) / n
        gz = sum(s.gyro_dps[2] - bz for s in imu_samples) / n
        last_accel = imu_samples[-1].accel_g

        yaw_dps, pitch_dps = self._player_space_rates(gx, gy, gz, last_accel)

        speed = math.hypot(yaw_dps, pitch_dps)
        if speed <= self.config.deadzone_dps:
            self._ema_dx *= 0.5
            self._ema_dy *= 0.5
            return None

        # Subtract deadzone smoothly so onset has no jump
        active_scale = (speed - self.config.deadzone_dps) / speed
        yaw_dps *= active_scale
        pitch_dps *= active_scale

        if self.config.flip_x:
            yaw_dps = -yaw_dps
        if self.config.flip_y:
            pitch_dps = -pitch_dps

        # Adaptive acceleration for fast flicks
        accel_mult = 1.0 + self.config.accel_gain * max(0.0, speed - self.config.deadzone_dps)
        sens = self.config.sensitivity * accel_mult
        if precision_held:
            sens *= self.config.precision_scale

        # Scale by dt (normalized around 60 Hz = 1/60s)
        frame_dt = max(0.002, min(0.05, dt))
        raw_dx = yaw_dps * sens * frame_dt
        raw_dy = pitch_dps * sens * frame_dt

        alpha = max(0.05, min(1.0, self.config.smoothing_alpha))
        self._ema_dx = alpha * raw_dx + (1.0 - alpha) * self._ema_dx
        self._ema_dy = alpha * raw_dy + (1.0 - alpha) * self._ema_dy

        if abs(self._ema_dx) < 0.08 and abs(self._ema_dy) < 0.08:
            return None

        return InputAction(
            action=ActionType.MOVE_DELTA,
            delta_xy=(self._ema_dx, self._ema_dy),
        )
