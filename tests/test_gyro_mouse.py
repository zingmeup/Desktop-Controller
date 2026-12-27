"""Unit tests for the GyroMouseEngine."""

from desktop_controller.gyro_mouse import GyroMouseEngine
from desktop_controller.types import ActionType, AppConfig, ImuSample


def test_calibration_and_deadzone() -> None:
    cfg = AppConfig(deadzone_dps=2.0, smoothing_alpha=1.0)
    engine = GyroMouseEngine(cfg, calibration_samples=3)

    # First 3 samples calibrate bias to (1.0, -2.0, 0.5)
    act = engine.process((ImuSample((1.0, -2.0, 0.5)), ImuSample((1.0, -2.0, 0.5)), ImuSample((1.0, -2.0, 0.5))), dt=1 / 60)
    assert act is None
    assert not engine.is_calibrating
    assert engine.bias_dps == (1.0, -2.0, 0.5)

    # Stationary sample (equals bias) -> within deadzone -> None
    assert engine.process((ImuSample((1.0, -2.0, 0.5)),), dt=1 / 60) is None


def test_yaw_pitch_direction_and_clutch() -> None:
    cfg = AppConfig(sensitivity=20.0, deadzone_dps=1.0, smoothing_alpha=1.0, accel_gain=0.0, flip_y=False)
    engine = GyroMouseEngine(cfg, calibration_samples=1)
    engine.process((ImuSample((0.0, 0.0, 0.0)),), dt=1 / 60)

    # Turning right (gz = -10 dps) and pitching up (gy = +10 dps) -> +dx, -dy
    act = engine.process((ImuSample((0.0, 10.0, -10.0), accel_g=(0.0, 0.0, 1.0)),), dt=1 / 60)
    assert act is not None
    assert act.action == ActionType.MOVE_DELTA
    assert act.delta_xy[0] > 0.0
    assert act.delta_xy[1] < 0.0

    # Default AppConfig has flip_y=True -> pitching up gives +dy
    cfg_flipped = AppConfig(sensitivity=20.0, deadzone_dps=1.0, smoothing_alpha=1.0, accel_gain=0.0)
    assert cfg_flipped.flip_y is True
    engine_flipped = GyroMouseEngine(cfg_flipped, calibration_samples=1)
    engine_flipped.process((ImuSample((0.0, 0.0, 0.0)),), dt=1 / 60)
    act_flipped = engine_flipped.process((ImuSample((0.0, 10.0, -10.0), accel_g=(0.0, 0.0, 1.0)),), dt=1 / 60)
    assert act_flipped is not None
    assert act_flipped.delta_xy[1] > 0.0

    # Clutch held freezes output
    assert engine.process((ImuSample((0.0, 10.0, -10.0)),), dt=1 / 60, clutch_held=True) is None


def test_precision_mode_scales_delta() -> None:
    cfg = AppConfig(sensitivity=20.0, precision_scale=0.25, deadzone_dps=0.0, smoothing_alpha=1.0, accel_gain=0.0)
    engine = GyroMouseEngine(cfg, calibration_samples=1)
    engine.process((ImuSample((0.0, 0.0, 0.0)),), dt=1 / 60)

    normal = engine.process((ImuSample((0.0, 0.0, -10.0)),), dt=1 / 60, precision_held=False)
    precise = engine.process((ImuSample((0.0, 0.0, -10.0)),), dt=1 / 60, precision_held=True)
    assert normal is not None and precise is not None
    assert abs(precise.delta_xy[0] - normal.delta_xy[0] * 0.25) < 1e-6
