"""Nintendo Switch Pro Controller HID + 6-axis IMU driver."""

from __future__ import annotations

import contextlib
import struct
import time

import hid

from desktop_controller.types import Button, ControllerPacket, ImuSample

NINTENDO_VENDOR_ID = 0x057E
PRO_CONTROLLER_PRODUCT_ID = 0x2009

_GYRO_DPS_PER_LSB = 0.070
_ACCEL_G_PER_LSB = 1.0 / 4096.0
_STICK_CENTER = 2048.0
_STICK_HALF_RANGE = 1450.0

# Neutral rumble bytes (no vibration)
_NEUTRAL_RUMBLE = [0x00, 0x01, 0x40, 0x40, 0x00, 0x01, 0x40, 0x40]


def _normalize_stick(raw: int, center: float = _STICK_CENTER) -> float:
    norm = (float(raw) - center) / _STICK_HALF_RANGE
    if norm > 1.0:
        return 1.0
    if norm < -1.0:
        return -1.0
    return norm


def parse_pro_controller_report(data: bytes | list[int], timestamp: float = 0.0) -> ControllerPacket | None:
    """Parse a 49-byte (or 64-byte) Switch Pro Controller 0x30 input report."""
    if len(data) < 49 or data[0] != 0x30:
        return None

    battery_level = (data[2] >> 4) & 0x0F

    b_right = data[3]
    b_shared = data[4]
    b_left = data[5]

    pressed: set[Button] = set()
    if b_right & 0x01:
        pressed.add(Button.Y)
    if b_right & 0x02:
        pressed.add(Button.X)
    if b_right & 0x04:
        pressed.add(Button.B)
    if b_right & 0x08:
        pressed.add(Button.A)
    if b_right & 0x40:
        pressed.add(Button.R)
    if b_right & 0x80:
        pressed.add(Button.ZR)

    if b_shared & 0x01:
        pressed.add(Button.MINUS)
    if b_shared & 0x02:
        pressed.add(Button.PLUS)
    if b_shared & 0x04:
        pressed.add(Button.R3)
    if b_shared & 0x08:
        pressed.add(Button.L3)
    if b_shared & 0x10:
        pressed.add(Button.HOME)
    if b_shared & 0x20:
        pressed.add(Button.CAPTURE)

    if b_left & 0x01:
        pressed.add(Button.DPAD_DOWN)
    if b_left & 0x02:
        pressed.add(Button.DPAD_UP)
    if b_left & 0x04:
        pressed.add(Button.DPAD_RIGHT)
    if b_left & 0x08:
        pressed.add(Button.DPAD_LEFT)
    if b_left & 0x40:
        pressed.add(Button.L)
    if b_left & 0x80:
        pressed.add(Button.ZL)

    lx_raw = data[6] | ((data[7] & 0x0F) << 8)
    ly_raw = (data[7] >> 4) | (data[8] << 4)
    rx_raw = data[9] | ((data[10] & 0x0F) << 8)
    ry_raw = (data[10] >> 4) | (data[11] << 4)

    raw_bytes = bytes(data[13:49])
    imu_samples: list[ImuSample] = []
    for offset in (0, 12, 24):
        ax, ay, az, gx, gy, gz = struct.unpack_from("<hhhhhh", raw_bytes, offset)
        imu_samples.append(
            ImuSample(
                gyro_dps=(gx * _GYRO_DPS_PER_LSB, gy * _GYRO_DPS_PER_LSB, gz * _GYRO_DPS_PER_LSB),
                accel_g=(ax * _ACCEL_G_PER_LSB, ay * _ACCEL_G_PER_LSB, az * _ACCEL_G_PER_LSB),
            )
        )

    return ControllerPacket(
        timestamp=timestamp,
        buttons=frozenset(pressed),
        left_stick=(_normalize_stick(lx_raw), _normalize_stick(ly_raw)),
        right_stick=(_normalize_stick(rx_raw), _normalize_stick(ry_raw)),
        imu_samples=tuple(imu_samples),
        battery_level=battery_level,
        raw_button_bytes=(b_right, b_shared, b_left),
    )


class ProControllerDevice:
    """Manages connection, IMU initialization, LEDs, rumble, and non-blocking reads."""

    def __init__(
        self,
        vendor_id: int = NINTENDO_VENDOR_ID,
        product_id: int = PRO_CONTROLLER_PRODUCT_ID,
    ) -> None:
        self.vendor_id = vendor_id
        self.product_id = product_id
        self._dev: hid.device | None = None
        self._pkt_counter = 0
        self._rumble_off_at = 0.0

    @property
    def is_connected(self) -> bool:
        return self._dev is not None

    @staticmethod
    def is_available(
        vendor_id: int = NINTENDO_VENDOR_ID,
        product_id: int = PRO_CONTROLLER_PRODUCT_ID,
    ) -> bool:
        return len(hid.enumerate(vendor_id, product_id)) > 0

    def _next_counter(self) -> int:
        val = self._pkt_counter & 0x0F
        self._pkt_counter += 1
        return val

    def _send_subcommand(self, subcmd: int, data: list[int]) -> None:
        if self._dev is None:
            return
        buf = [0x01, self._next_counter(), *_NEUTRAL_RUMBLE, subcmd, *data]
        buf.extend([0x00] * (49 - len(buf)))
        self._dev.write(buf)

    def open(self) -> bool:
        """Open the Switch Pro Controller and enable 0x30 full input + IMU mode."""
        self.close()
        if not self.is_available(self.vendor_id, self.product_id):
            return False
        try:
            dev = hid.device()
            dev.open(self.vendor_id, self.product_id)
            self._dev = dev
            self._send_subcommand(0x03, [0x30])  # Standard full input report mode
            time.sleep(0.03)
            self._send_subcommand(0x40, [0x01])  # Enable 6-axis IMU
            time.sleep(0.03)
            self._send_subcommand(0x48, [0x01])  # Enable rumble
            time.sleep(0.02)
            self._send_subcommand(0x30, [0x01])  # Player 1 LED on
            dev.set_nonblocking(True)
            return True
        except Exception:
            self.close()
            return False

    def close(self) -> None:
        if self._dev is not None:
            with contextlib.suppress(Exception):
                self._send_subcommand(0x30, [0x00])
            with contextlib.suppress(Exception):
                self._dev.close()
            self._dev = None

    def set_player_leds(self, mask: int) -> None:
        """Set the 4 Player LEDs (lower 4 bits = LED1..LED4)."""
        with contextlib.suppress(Exception):
            self._send_subcommand(0x30, [mask & 0x0F])

    def pulse_rumble(self, duration_s: float = 0.036, strength: float = 0.65) -> None:
        """Start a brief non-blocking tactile rumble pulse at the given strength [0.1..1.0]."""
        if self._dev is None:
            return
        try:
            s = max(0.1, min(1.0, strength))
            amp_hi = int(round(0x18 + s * (0xC8 - 0x18)))
            amp_lo = int(round(0x40 + s * (0x72 - 0x40)))
            on_buf = [
                0x10,
                self._next_counter(),
                0x80,
                0x80,
                amp_lo,
                amp_hi,
                0x80,
                0x80,
                amp_lo,
                amp_hi,
            ]
            on_buf.extend([0x00] * (49 - len(on_buf)))
            self._dev.write(on_buf)
            self._rumble_off_at = time.monotonic() + max(0.015, min(0.12, duration_s))
        except Exception:
            pass

    def _update_rumble(self) -> None:
        if self._rumble_off_at > 0.0 and time.monotonic() >= self._rumble_off_at:
            self._rumble_off_at = 0.0
            if self._dev is not None:
                with contextlib.suppress(Exception):
                    off_buf = [0x10, self._next_counter(), *_NEUTRAL_RUMBLE]
                    off_buf.extend([0x00] * (49 - len(off_buf)))
                    self._dev.write(off_buf)

    def read_packets(self, max_reads: int = 16) -> list[ControllerPacket]:
        """Drain available HID packets and return parsed 0x30 reports."""
        if self._dev is None:
            return []
        self._update_rumble()
        packets: list[ControllerPacket] = []
        now = time.monotonic()
        try:
            for _ in range(max_reads):
                raw = self._dev.read(64)
                if not raw:
                    break
                pkt = parse_pro_controller_report(raw, timestamp=now)
                if pkt is not None:
                    packets.append(pkt)
        except Exception:
            self.close()
        return packets
