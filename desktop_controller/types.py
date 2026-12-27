"""Shared data types, button enums, action definitions, and extensible shortcut specs."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto


class Button(Enum):
    """Logical buttons on a generic game controller."""

    A = auto()
    B = auto()
    X = auto()
    Y = auto()
    L = auto()
    R = auto()
    ZL = auto()
    ZR = auto()
    MINUS = auto()
    PLUS = auto()
    L3 = auto()
    R3 = auto()
    HOME = auto()
    CAPTURE = auto()
    DPAD_UP = auto()
    DPAD_DOWN = auto()
    DPAD_LEFT = auto()
    DPAD_RIGHT = auto()


class ActionType(Enum):
    """OS-level and internal actions dispatched by the controller."""

    UNASSIGNED = auto()
    MOVE_DELTA = auto()
    RECENTER_CURSOR = auto()
    NEXT_SCREEN = auto()
    LEFT_CLICK = auto()
    CMD_LEFT_CLICK = auto()
    LEFT_DOWN = auto()
    LEFT_UP = auto()
    RIGHT_CLICK = auto()
    SCROLL = auto()
    CMD_SCROLL = auto()
    DESKTOP_LEFT = auto()
    DESKTOP_RIGHT = auto()
    MISSION_CONTROL = auto()
    APP_WINDOWS = auto()
    SHOW_DESKTOP = auto()
    TAB_PREV = auto()
    TAB_NEXT = auto()
    APP_BACK = auto()
    APP_FORWARD = auto()
    NEW_TAB = auto()
    CLOSE_TAB = auto()
    MINIMIZE_WINDOW = auto()
    MAXIMIZE_WINDOW = auto()
    CLOSE_WINDOW = auto()
    ENTER = auto()
    ESCAPE = auto()
    SPACE = auto()
    TAB = auto()
    SPOTLIGHT = auto()
    APP_SWITCHER = auto()
    APP_SWITCHER_END = auto()
    CYCLE_APP_WINDOWS = auto()
    ZOOM_IN = auto()
    ZOOM_OUT = auto()
    PAGE_UP = auto()
    PAGE_DOWN = auto()
    ARROW_UP = auto()
    ARROW_DOWN = auto()
    ARROW_LEFT = auto()
    ARROW_RIGHT = auto()
    CMD_ARROW_UP = auto()
    CMD_ARROW_DOWN = auto()
    CMD_ARROW_LEFT = auto()
    CMD_ARROW_RIGHT = auto()
    VOLUME_UP = auto()
    VOLUME_DOWN = auto()
    MUTE_AUDIO = auto()
    BRIGHTNESS_UP = auto()
    BRIGHTNESS_DOWN = auto()
    PLAY_PAUSE = auto()
    MEDIA_PREV = auto()
    MEDIA_NEXT = auto()
    TOGGLE_DICTATION = auto()
    TOGGLE_PAUSE = auto()
    TOGGLE_GYRO = auto()
    OPEN_SETTINGS = auto()
    RECALIBRATE_GYRO = auto()
    QUICK_ORB_TOGGLE = auto()
    QUICK_KEY_ORB_TOGGLE = auto()
    KEY_SHORTCUT = auto()
    OPEN_APP = auto()


class StickMode(Enum):
    """Continuous or discrete role assigned to an analog stick on a given layer."""

    NONE = auto()
    POINTER = auto()
    SCROLL = auto()
    CMD_SCROLL = auto()
    TEXT_ARROWS = auto()
    ZONES = auto()


@dataclass(frozen=True)
class ShortcutSpec:
    """Declarative macOS keyboard shortcut or modifier+mouse click."""

    keycode: int = -1
    modifiers: tuple[str, ...] = ()  # e.g. ("cmd", "shift", "ctrl", "alt", "fn")
    label: str = ""
    mouse_button: str = ""  # "", "left", "right", "middle"


@dataclass(frozen=True)
class InputAction:
    """Single action emitted by the gyro engine or button mapper."""

    action: ActionType
    delta_xy: tuple[float, float] = (0.0, 0.0)
    scroll_dx_dy: tuple[float, float] = (0.0, 0.0)
    shortcut: ShortcutSpec | None = None
    app_name: str = ""
    label: str = ""


@dataclass(frozen=True)
class ImuSample:
    """Single 6-axis IMU sample in physical units (deg/s and g)."""

    gyro_dps: tuple[float, float, float]  # (gx, gy, gz) in deg/s
    accel_g: tuple[float, float, float] = (0.0, 0.0, 1.0)


@dataclass
class ControllerPacket:
    """Parsed state from one controller HID input report."""

    timestamp: float
    buttons: frozenset[Button] = field(default_factory=frozenset)
    left_stick: tuple[float, float] = (0.0, 0.0)   # normalized [-1.0, 1.0], +Y is up
    right_stick: tuple[float, float] = (0.0, 0.0)  # normalized [-1.0, 1.0], +Y is up
    imu_samples: tuple[ImuSample, ...] = ()
    battery_level: int = 8
    raw_button_bytes: tuple[int, int, int] = (0, 0, 0)


@dataclass
class AppConfig:
    """Runtime-tunable configuration for gyro pointing, stick pointer, scrolling, and feedback."""

    sensitivity: float = 16.0          # gyro pixels per (deg/s * dt)
    gyro_enabled: bool = True          # allow disabling gyro while keeping stick pointer
    stick_pointer_speed: float = 14.0  # right-stick pixels per tick at full deflection
    stick_pointer_deadzone: float = 0.14
    precision_scale: float = 0.35      # multiplier when L precision mode is held
    deadzone_dps: float = 1.4          # deg/s deadzone to suppress hand tremor
    smoothing_alpha: float = 0.42      # EMA smoothing [0.05..1.0], lower = smoother
    accel_gain: float = 0.025          # velocity-based acceleration for fast flicks
    flip_x: bool = False
    flip_y: bool = True
    stick_pointer_flip_x: bool = False
    stick_pointer_flip_y: bool = False
    text_nav_speed: float = 0.30       # 0.10 (slow) .. 1.00 (fast), default low for precision
    scroll_speed: float = 26.0         # pixels per tick at full stick deflection
    scroll_deadzone: float = 0.16
    scroll_flip_x: bool = False
    scroll_flip_y: bool = False
    drag_hold_s: float = 0.22          # seconds holding Left Click to enter drag
    orb_tint: str = "clear"
    quick_key_tint: str = "clear"
    rumble_enabled: bool = True
    rumble_strength: float = 0.65      # 0.10 .. 1.00 HD rumble amplitude
    active_profile: str = "default"
