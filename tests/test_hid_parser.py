"""Unit tests for Switch Pro Controller 0x30 HID report parsing."""

import struct

from desktop_controller.hid_pro_controller import parse_pro_controller_report
from desktop_controller.types import Button


def _make_report(
    b_right: int = 0,
    b_shared: int = 0,
    b_left: int = 0,
    lx: int = 2048,
    ly: int = 2048,
    rx: int = 2048,
    ry: int = 2048,
    imu: tuple[int, int, int, int, int, int] = (0, 0, 4096, 0, 0, 0),
) -> bytearray:
    buf = bytearray(49)
    buf[0] = 0x30
    buf[2] = 0x80  # Battery 8/8
    buf[3] = b_right
    buf[4] = b_shared
    buf[5] = b_left
    buf[6] = lx & 0xFF
    buf[7] = ((lx >> 8) & 0x0F) | ((ly & 0x0F) << 4)
    buf[8] = (ly >> 4) & 0xFF
    buf[9] = rx & 0xFF
    buf[10] = ((rx >> 8) & 0x0F) | ((ry & 0x0F) << 4)
    buf[11] = (ry >> 4) & 0xFF
    for offset in (13, 25, 37):
        struct.pack_into("<hhhhhh", buf, offset, *imu)
    return buf


def test_parse_ignores_non_0x30_reports() -> None:
    assert parse_pro_controller_report(bytearray([0x21] + [0] * 48)) is None
    assert parse_pro_controller_report(bytearray([0x30] * 10)) is None


def test_parse_buttons_sticks_and_imu() -> None:
    buf = _make_report(
        b_right=0x81,   # Y + ZR
        b_shared=0x20,  # CAPTURE
        b_left=0x48,    # L + DPAD_LEFT
        lx=3498,
        ly=598,
        imu=(0, 0, 4096, 100, -200, 300),
    )
    pkt = parse_pro_controller_report(buf, timestamp=1.25)
    assert pkt is not None
    assert pkt.timestamp == 1.25
    assert pkt.battery_level == 8
    assert pkt.buttons == frozenset({Button.Y, Button.ZR, Button.CAPTURE, Button.L, Button.DPAD_LEFT})
    assert pkt.left_stick[0] > 0.99
    assert pkt.left_stick[1] < -0.99
    assert abs(pkt.right_stick[0]) < 1e-6
    assert len(pkt.imu_samples) == 3
    assert abs(pkt.imu_samples[0].accel_g[2] - 1.0) < 1e-4
    assert abs(pkt.imu_samples[0].gyro_dps[2] - 21.0) < 1e-4
