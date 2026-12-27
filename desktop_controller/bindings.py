"""Declarative, extensible button/stick mapping and custom keyboard shortcut helpers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, auto

from desktop_controller.types import ActionType, Button, InputAction, ShortcutSpec, StickMode

# Common macOS virtual keycodes for plug-in shortcuts via shortcut("cmd+shift+t")
KEYCODES: dict[str, int] = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26,
    "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35,
    "return": 36, "enter": 36, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46,
    "tab": 48, "space": 49, "backspace": 51, "escape": 53, "esc": 53,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
    "delete": 117, "left": 123, "right": 124, "down": 125, "up": 126,
    "page_up": 116, "page_down": 121,
}

_MOD_ALIASES: dict[str, str] = {
    "cmd": "cmd", "command": "cmd",
    "ctrl": "ctrl", "control": "ctrl",
    "alt": "alt", "opt": "alt", "option": "alt",
    "shift": "shift",
    "fn": "fn",
}


_MOUSE_ALIASES: dict[str, str] = {
    "click": "left",
    "left_click": "left",
    "right_click": "right",
    "middle_click": "middle",
}


def shortcut(combo: str, label: str = "") -> InputAction:
    """Build a KEY_SHORTCUT InputAction from a human-readable combo like 'cmd+shift+4' or 'cmd+click'."""
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty shortcut combo")
    key_name = parts[-1]
    mods: list[str] = []
    for raw_mod in parts[:-1]:
        if raw_mod not in _MOD_ALIASES:
            raise ValueError(f"Unknown modifier: {raw_mod!r}")
        norm = _MOD_ALIASES[raw_mod]
        if norm not in mods:
            mods.append(norm)
    if key_name in _MOUSE_ALIASES:
        mouse_btn = _MOUSE_ALIASES[key_name]
        spec = ShortcutSpec(keycode=-1, modifiers=tuple(mods), label=label or combo, mouse_button=mouse_btn)
        return InputAction(action=ActionType.KEY_SHORTCUT, shortcut=spec, label=spec.label)
    if key_name not in KEYCODES:
        raise ValueError(f"Unknown key name: {key_name!r}")
    spec = ShortcutSpec(keycode=KEYCODES[key_name], modifiers=tuple(mods), label=label or combo)
    return InputAction(action=ActionType.KEY_SHORTCUT, shortcut=spec, label=spec.label)


def open_app(app_name: str, label: str = "") -> InputAction:
    """Build an OPEN_APP InputAction to launch or focus a macOS application."""
    return InputAction(action=ActionType.OPEN_APP, app_name=app_name, label=label or app_name)


@dataclass(frozen=True)
class OrbItem:
    """Single slice in the + Quick-Action Liquid Glass Orb."""

    label: str
    icon: str
    action: InputAction


MAX_ORB_ITEMS = 12

# Curated SF Symbols with friendly labels for the Quick Action icon picker
ORB_ICON_CATALOG: list[tuple[str, str]] = [
    ("Desktop", "macwindow.on.rectangle"),
    ("Screenshot", "camera.viewfinder"),
    ("Mute", "speaker.slash"),
    ("Volume", "speaker.wave.2"),
    ("Lock", "lock"),
    ("Settings", "gearshape"),
    ("Browser", "safari"),
    ("Terminal", "terminal"),
    ("Notes", "note.text"),
    ("Finder", "folder"),
    ("Music", "music.note"),
    ("Messages", "message"),
    ("Mail", "envelope"),
    ("Calendar", "calendar"),
    ("Search", "magnifyingglass"),
    ("Focus", "moon"),
    ("Spark", "bolt"),
    ("Star", "star"),
    ("Heart", "heart"),
    ("Mic", "mic"),
    ("Controller", "gamecontroller"),
    ("Display", "display"),
    ("Wi-Fi", "wifi"),
    ("Bluetooth", "antenna.radiowaves.left.and.right"),
    ("Trash", "trash"),
    ("Share", "square.and.arrow.up"),
    ("Download", "arrow.down.circle"),
    ("Refresh", "arrow.clockwise"),
    ("Bookmark", "bookmark"),
    ("Backspace", "delete.left"),
    ("Return", "return"),
    ("Copy", "doc.on.doc"),
    ("Paste", "doc.on.clipboard"),
    ("Cut", "scissors"),
    ("Undo", "arrow.uturn.backward"),
    ("Select All", "checkmark.square"),
    ("Save", "square.and.arrow.down"),
    ("Interrupt", "xmark.octagon"),
    ("Keyboard", "keyboard"),
    ("Power", "power"),
]


def format_shortcut_display(spec: ShortcutSpec) -> str:
    """Format a ShortcutSpec with macOS symbols like '⌘⇧4' or '⌘Click'."""
    mod_syms = {"ctrl": "⌃", "alt": "⌥", "shift": "⇧", "cmd": "⌘", "fn": "fn "}
    prefix = "".join(mod_syms.get(m, m) for m in spec.modifiers)
    if spec.mouse_button:
        mouse_names = {"left": "Click", "right": "Right Click", "middle": "Middle Click"}
        return f"{prefix}{mouse_names.get(spec.mouse_button, spec.mouse_button.title() + ' Click')}"
    key_name = next((k.upper() for k, v in KEYCODES.items() if v == spec.keycode), f"#{spec.keycode}")
    return f"{prefix}{key_name}"


def default_quick_key_items() -> list[OrbItem]:
    """Return a 12-item Quick Key preset set of common macOS keyboard shortcuts."""
    return [
        OrbItem("Backspace", "delete.left", shortcut("backspace", label="Backspace")),
        OrbItem("Del Word", "delete.left.fill", shortcut("alt+backspace", label="Del Word")),
        OrbItem("Newline", "return", shortcut("shift+return", label="Newline")),
        OrbItem("Copy", "doc.on.doc", shortcut("cmd+c", label="Copy")),
        OrbItem("Paste", "doc.on.clipboard", shortcut("cmd+v", label="Paste")),
        OrbItem("Cut", "scissors", shortcut("cmd+x", label="Cut")),
        OrbItem("Undo", "arrow.uturn.backward", shortcut("cmd+z", label="Undo")),
        OrbItem("Select All", "checkmark.square", shortcut("cmd+a", label="Select All")),
        OrbItem("Find", "magnifyingglass", shortcut("cmd+f", label="Find")),
        OrbItem("Save", "square.and.arrow.down", shortcut("cmd+s", label="Save")),
        OrbItem("Refresh", "arrow.clockwise", shortcut("cmd+r", label="Refresh")),
        OrbItem("Ctrl+C", "xmark.octagon", shortcut("ctrl+c", label="Ctrl+C")),
    ]


def default_orb_items() -> list[OrbItem]:
    """Default 8-slice Quick-Action Orb (clockwise from 12 o'clock) using SF Symbol names."""
    return [
        OrbItem("Show Desktop", "macwindow.on.rectangle", InputAction(ActionType.SHOW_DESKTOP, label="Show Desktop")),
        OrbItem("Screenshot", "camera.viewfinder", shortcut("cmd+shift+4", label="Screenshot")),
        OrbItem("Mute Audio", "speaker.slash", InputAction(ActionType.MUTE_AUDIO, label="Mute Audio")),
        OrbItem("Lock Screen", "lock", shortcut("ctrl+cmd+q", label="Lock Screen")),
        OrbItem("Settings", "gearshape", open_app("System Settings", label="System Settings")),
        OrbItem("Safari", "safari", open_app("Safari", label="Safari")),
        OrbItem("Terminal", "terminal", open_app("Terminal", label="Terminal")),
        OrbItem("Notes", "note.text", open_app("Notes", label="Notes")),
    ]


ASSIGNABLE_ACTION_GROUPS: list[tuple[str, list[tuple[str, ActionType]]]] = [
    (
        "Mouse & Pointer",
        [
            ("Left Click", ActionType.LEFT_CLICK),
            ("Cmd + Left Click", ActionType.CMD_LEFT_CLICK),
            ("Right Click", ActionType.RIGHT_CLICK),
            ("Recenter Cursor", ActionType.RECENTER_CURSOR),
            ("Next Screen", ActionType.NEXT_SCREEN),
            ("Toggle Gyroscope", ActionType.TOGGLE_GYRO),
            ("Recalibrate Gyro", ActionType.RECALIBRATE_GYRO),
        ],
    ),
    (
        "Keys & Navigation",
        [
            ("Enter / Return", ActionType.ENTER),
            ("Escape", ActionType.ESCAPE),
            ("Space", ActionType.SPACE),
            ("Tab", ActionType.TAB),
            ("Page Up", ActionType.PAGE_UP),
            ("Page Down", ActionType.PAGE_DOWN),
            ("Cmd + Up", ActionType.CMD_ARROW_UP),
            ("Cmd + Down", ActionType.CMD_ARROW_DOWN),
            ("Cmd + Left", ActionType.CMD_ARROW_LEFT),
            ("Cmd + Right", ActionType.CMD_ARROW_RIGHT),
        ],
    ),
    (
        "Tabs & Browser",
        [
            ("New Tab (Cmd+T)", ActionType.NEW_TAB),
            ("Close Tab (Cmd+W)", ActionType.CLOSE_TAB),
            ("Prev Tab", ActionType.TAB_PREV),
            ("Next Tab", ActionType.TAB_NEXT),
            ("Browser Back", ActionType.APP_BACK),
            ("Browser Forward", ActionType.APP_FORWARD),
            ("Zoom In (Cmd+=)", ActionType.ZOOM_IN),
            ("Zoom Out (Cmd+-)", ActionType.ZOOM_OUT),
        ],
    ),
    (
        "Windows & Spaces",
        [
            ("App Switcher (Cmd+Tab)", ActionType.APP_SWITCHER),
            ("Cycle Windows (Cmd+~)", ActionType.CYCLE_APP_WINDOWS),
            ("Minimize Window (Cmd+M)", ActionType.MINIMIZE_WINDOW),
            ("Full Screen (Ctrl+Cmd+F)", ActionType.MAXIMIZE_WINDOW),
            ("Close Window (Cmd+Shift+W)", ActionType.CLOSE_WINDOW),
            ("Mission Control", ActionType.MISSION_CONTROL),
            ("App Windows", ActionType.APP_WINDOWS),
            ("Show Desktop", ActionType.SHOW_DESKTOP),
            ("Desktop Left", ActionType.DESKTOP_LEFT),
            ("Desktop Right", ActionType.DESKTOP_RIGHT),
        ],
    ),
    (
        "Media & Brightness",
        [
            ("Play / Pause Media", ActionType.PLAY_PAUSE),
            ("Previous Track", ActionType.MEDIA_PREV),
            ("Next Track", ActionType.MEDIA_NEXT),
            ("Volume Up", ActionType.VOLUME_UP),
            ("Volume Down", ActionType.VOLUME_DOWN),
            ("Mute Audio", ActionType.MUTE_AUDIO),
            ("Brightness High", ActionType.BRIGHTNESS_UP),
            ("Brightness Low", ActionType.BRIGHTNESS_DOWN),
        ],
    ),
    (
        "System & Orbs",
        [
            ("Spotlight (Cmd+Space)", ActionType.SPOTLIGHT),
            ("Toggle Voice Dictation", ActionType.TOGGLE_DICTATION),
            ("Quick Action Orb", ActionType.QUICK_ORB_TOGGLE),
            ("Quick Key Orb", ActionType.QUICK_KEY_ORB_TOGGLE),
            ("Open Settings", ActionType.OPEN_SETTINGS),
            ("Pause / Resume", ActionType.TOGGLE_PAUSE),
        ],
    ),
]

ASSIGNABLE_ACTIONS: list[tuple[str, ActionType]] = [
    ("Unassigned", ActionType.UNASSIGNED),
    *[item for _group, items in ASSIGNABLE_ACTION_GROUPS for item in items],
    ("Custom Shortcut…", ActionType.KEY_SHORTCUT),
]


class Layer(Enum):
    """Active modifier layer determined by held trigger/bumper buttons."""

    BASE = auto()
    ZL = auto()
    ZR = auto()
    ZL_ZR = auto()
    L = auto()
    ZL_L = auto()


def layers_for_scheme(scheme: str) -> list[tuple[Layer, str]]:
    """Return ordered (Layer, UI label) pairs for a MappingProfile.layer_scheme."""
    if scheme == "zl_l":
        return [
            (Layer.BASE, "Base"),
            (Layer.ZL, "ZL"),
            (Layer.L, "L"),
            (Layer.ZL_L, "ZL + L"),
        ]
    return [
        (Layer.BASE, "Base"),
        (Layer.ZL, "ZL"),
        (Layer.ZR, "ZR"),
        (Layer.ZL_ZR, "ZL + ZR"),
    ]


@dataclass(frozen=True)
class ButtonTrigger:
    """Identifies a button press on a specific modifier layer."""

    button: Button
    layer: Layer = Layer.BASE


@dataclass(frozen=True)
class StickZoneTrigger:
    """Identifies a discrete directional flick on a stick in a modifier layer."""

    stick: str  # "left" or "right"
    direction: str  # "up", "down", "left", "right"
    layer: Layer = Layer.BASE


@dataclass
class MappingProfile:
    """Declarative mapping table; users can mutate or replace entries to customize shortcuts."""

    button_press: dict[ButtonTrigger, InputAction] = field(default_factory=dict)
    stick_zones: dict[StickZoneTrigger, InputAction] = field(default_factory=dict)
    stick_modes: dict[tuple[str, Layer], StickMode] = field(default_factory=dict)
    chords: dict[frozenset[Button], InputAction] = field(default_factory=dict)
    precision_layer: Layer = Layer.ZL_ZR
    profile_id: str = "default"
    profile_name: str = "Default (4-Layer: ZL / ZR)"
    base_profile_id: str = "default"
    layer_scheme: str = "zl_zr"
    left_click_button: Button = Button.L
    suppress_gyro_on_zl: bool = True

    def bind_button(self, button: Button, action: InputAction, layer: Layer = Layer.BASE) -> None:
        """Bind a button press on a specific modifier layer to an InputAction."""
        self.button_press[ButtonTrigger(button, layer)] = action

    def bind_chord(self, buttons: frozenset[Button], action: InputAction) -> None:
        """Bind a multi-button combination (chord) to an InputAction."""
        self.chords[buttons] = action

    def bind_shortcut(
        self, button: Button, combo: str, label: str = "", layer: Layer = Layer.BASE
    ) -> None:
        """Bind a custom keyboard shortcut string (e.g. 'cmd+shift+4') to a button."""
        self.bind_button(button, shortcut(combo, label=label or combo), layer=layer)

    def bind_stick_zone(
        self, stick: str, direction: str, action: InputAction, layer: Layer = Layer.BASE
    ) -> None:
        """Bind a directional stick zone on a modifier layer to an InputAction."""
        self.stick_zones[StickZoneTrigger(stick, direction, layer)] = action

    def bind_stick_mode(self, stick: str, layer: Layer, mode: StickMode) -> None:
        """Assign a continuous/discrete StickMode to a stick on a specific layer."""
        self.stick_modes[(stick, layer)] = mode


def default_mapping_profile() -> MappingProfile:
    """Create the default generic controller mapping profile."""
    profile = MappingProfile()

    # Center / system controls (Base)
    profile.bind_button(Button.HOME, InputAction(ActionType.TOGGLE_PAUSE, label="Pause/Resume"))
    profile.bind_button(Button.MINUS, InputAction(ActionType.TOGGLE_GYRO, label="Toggle Gyro"))
    profile.bind_button(Button.PLUS, InputAction(ActionType.QUICK_ORB_TOGGLE, label="Quick Action Orb"))
    profile.bind_button(Button.CAPTURE, InputAction(ActionType.TOGGLE_DICTATION, label="Toggle Voice Dictation"))
    profile.bind_button(Button.R3, InputAction(ActionType.RECENTER_CURSOR, label="Recenter"))

    # Mouse (Base)
    profile.bind_button(Button.L, InputAction(ActionType.LEFT_CLICK, label="Left Click"))
    profile.bind_button(Button.R, InputAction(ActionType.RIGHT_CLICK, label="Right Click"))

    # Face buttons (Base)
    profile.bind_button(Button.A, InputAction(ActionType.ENTER, label="Enter"))
    profile.bind_button(Button.B, InputAction(ActionType.ESCAPE, label="Escape"))
    profile.bind_button(Button.X, InputAction(ActionType.SPOTLIGHT, label="Spotlight"))
    profile.bind_button(Button.Y, shortcut("backspace", label="BACKSPACE"))

    # D-Pad (Base: Arrow keys)
    profile.bind_button(Button.DPAD_UP, InputAction(ActionType.ARROW_UP, label="Arrow Up"))
    profile.bind_button(Button.DPAD_DOWN, InputAction(ActionType.ARROW_DOWN, label="Arrow Down"))
    profile.bind_button(Button.DPAD_LEFT, InputAction(ActionType.ARROW_LEFT, label="Arrow Left"))
    profile.bind_button(Button.DPAD_RIGHT, InputAction(ActionType.ARROW_RIGHT, label="Arrow Right"))

    # ZL Held (Word / Text Layer)
    profile.bind_button(Button.A, shortcut("shift+w", label="⇧W"), Layer.ZL)
    profile.bind_button(Button.Y, shortcut("alt+backspace", label="⌥BACKSPACE"), Layer.ZL)
    profile.bind_button(Button.DPAD_LEFT, shortcut("alt+left", label="⌥LEFT"), Layer.ZL)
    profile.bind_button(Button.DPAD_RIGHT, shortcut("alt+right", label="⌥RIGHT"), Layer.ZL)
    profile.bind_button(Button.DPAD_UP, shortcut("alt+up", label="⌥UP"), Layer.ZL)
    profile.bind_button(Button.DPAD_DOWN, shortcut("alt+down", label="⌥DOWN"), Layer.ZL)

    # ZR Held (Window & Spaces Layer)
    profile.bind_button(Button.Y, InputAction(ActionType.MINIMIZE_WINDOW, label="Minimize"), Layer.ZR)
    profile.bind_button(Button.A, InputAction(ActionType.MAXIMIZE_WINDOW, label="Full Screen"), Layer.ZR)
    profile.bind_button(Button.B, InputAction(ActionType.CLOSE_WINDOW, label="Close Window"), Layer.ZR)
    profile.bind_button(Button.X, InputAction(ActionType.APP_SWITCHER, label="App Switcher"), Layer.ZR)
    profile.bind_button(Button.DPAD_UP, InputAction(ActionType.MISSION_CONTROL, label="Mission Control"), Layer.ZR)
    profile.bind_button(Button.DPAD_DOWN, InputAction(ActionType.APP_WINDOWS, label="App Windows"), Layer.ZR)
    profile.bind_button(Button.DPAD_LEFT, InputAction(ActionType.DESKTOP_LEFT, label="Desktop Left"), Layer.ZR)
    profile.bind_button(Button.DPAD_RIGHT, InputAction(ActionType.DESKTOP_RIGHT, label="Desktop Right"), Layer.ZR)

    # ZL + ZR Held (System Layer)
    profile.bind_button(Button.L3, InputAction(ActionType.PLAY_PAUSE, label="Play/Pause"), Layer.ZL_ZR)
    profile.bind_stick_zone("left", "up", InputAction(ActionType.VOLUME_UP, label="Vol +"), Layer.ZL_ZR)
    profile.bind_stick_zone("left", "down", InputAction(ActionType.VOLUME_DOWN, label="Vol -"), Layer.ZL_ZR)
    profile.bind_stick_zone("left", "left", InputAction(ActionType.MEDIA_PREV, label="Prev Track"), Layer.ZL_ZR)
    profile.bind_stick_zone("left", "right", InputAction(ActionType.MEDIA_NEXT, label="Next Track"), Layer.ZL_ZR)

    # Default stick roles per layer
    profile.bind_stick_mode("left", Layer.BASE, StickMode.SCROLL)
    profile.bind_stick_mode("right", Layer.BASE, StickMode.POINTER)
    profile.bind_stick_mode("left", Layer.ZL, StickMode.NONE)
    profile.bind_stick_mode("right", Layer.ZL, StickMode.NONE)
    profile.bind_stick_mode("left", Layer.ZR, StickMode.NONE)
    profile.bind_stick_mode("right", Layer.ZR, StickMode.POINTER)
    profile.bind_stick_mode("left", Layer.ZL_ZR, StickMode.ZONES)
    profile.bind_stick_mode("right", Layer.ZL_ZR, StickMode.POINTER)

    return profile


def modifier_first_mapping_profile() -> MappingProfile:
    """Modifier-First profile: ZL=⌘ Command, L=⌃ Control, R=Left Click, ZR=Right Click."""
    profile = MappingProfile(
        profile_id="modifier_first",
        profile_name="Modifier-First (ZL=⌘ · L=⌃ · R=Click)",
        base_profile_id="modifier_first",
        layer_scheme="zl_l",
        left_click_button=Button.R,
        suppress_gyro_on_zl=False,
        precision_layer=Layer.ZL_ZR,
    )

    # Center / system controls (Base)
    profile.bind_button(Button.HOME, InputAction(ActionType.TOGGLE_PAUSE, label="Pause/Resume"))
    profile.bind_button(Button.MINUS, InputAction(ActionType.TOGGLE_DICTATION, label="Dictation"))
    profile.bind_button(Button.PLUS, InputAction(ActionType.OPEN_SETTINGS, label="Open Settings"))
    profile.bind_button(Button.R3, InputAction(ActionType.RECENTER_CURSOR, label="Recenter"))
    profile.bind_button(Button.L3, InputAction(ActionType.QUICK_ORB_TOGGLE, label="Quick Orb"))
    profile.bind_chord(
        frozenset({Button.L3, Button.R3}),
        InputAction(ActionType.RECALIBRATE_GYRO, label="Recalibrate Gyro"),
    )

    # Mouse (Base)
    profile.bind_button(Button.R, InputAction(ActionType.LEFT_CLICK, label="Left Click"))
    profile.bind_button(Button.ZR, InputAction(ActionType.RIGHT_CLICK, label="Right Click"))

    # Face buttons (Base: real OS keys)
    profile.bind_button(Button.A, InputAction(ActionType.ENTER, label="Enter"))
    profile.bind_button(Button.B, InputAction(ActionType.ESCAPE, label="Escape"))
    profile.bind_button(Button.X, InputAction(ActionType.SPACE, label="Space"))
    profile.bind_button(Button.Y, InputAction(ActionType.TAB, label="Tab"))

    # D-Pad (Base: real Arrow Keys)
    profile.bind_button(Button.DPAD_UP, InputAction(ActionType.ARROW_UP, label="Up"))
    profile.bind_button(Button.DPAD_DOWN, InputAction(ActionType.ARROW_DOWN, label="Down"))
    profile.bind_button(Button.DPAD_LEFT, InputAction(ActionType.ARROW_LEFT, label="Left"))
    profile.bind_button(Button.DPAD_RIGHT, InputAction(ActionType.ARROW_RIGHT, label="Right"))

    # ZL Held (⌘ Command / App Layer)
    profile.bind_button(Button.R, InputAction(ActionType.CMD_LEFT_CLICK, label="Cmd+Click"), Layer.ZL)
    profile.bind_button(Button.A, InputAction(ActionType.NEW_TAB, label="New Tab"), Layer.ZL)
    profile.bind_button(Button.B, InputAction(ActionType.CLOSE_TAB, label="Close Tab"), Layer.ZL)
    profile.bind_button(Button.X, InputAction(ActionType.SPOTLIGHT, label="Spotlight"), Layer.ZL)
    profile.bind_button(Button.Y, InputAction(ActionType.APP_SWITCHER, label="App Switcher"), Layer.ZL)
    profile.bind_button(Button.MINUS, InputAction(ActionType.TOGGLE_GYRO, label="Toggle Gyro"), Layer.ZL)
    profile.bind_button(Button.DPAD_UP, InputAction(ActionType.CMD_ARROW_UP, label="Cmd+Up"), Layer.ZL)
    profile.bind_button(Button.DPAD_DOWN, InputAction(ActionType.CMD_ARROW_DOWN, label="Cmd+Down"), Layer.ZL)
    profile.bind_button(Button.DPAD_LEFT, InputAction(ActionType.CMD_ARROW_LEFT, label="Cmd+Left"), Layer.ZL)
    profile.bind_button(Button.DPAD_RIGHT, InputAction(ActionType.CMD_ARROW_RIGHT, label="Cmd+Right"), Layer.ZL)

    # L Held (⌃ Control / Window & Nav Layer)
    profile.bind_button(Button.A, InputAction(ActionType.MAXIMIZE_WINDOW, label="Full Screen"), Layer.L)
    profile.bind_button(Button.B, InputAction(ActionType.CLOSE_WINDOW, label="Close Window"), Layer.L)
    profile.bind_button(Button.X, InputAction(ActionType.CYCLE_APP_WINDOWS, label="Cycle Windows"), Layer.L)
    profile.bind_button(Button.Y, InputAction(ActionType.TAB_NEXT, label="Next Tab"), Layer.L)
    profile.bind_button(Button.DPAD_UP, InputAction(ActionType.MISSION_CONTROL, label="Mission Control"), Layer.L)
    profile.bind_button(Button.DPAD_DOWN, InputAction(ActionType.APP_WINDOWS, label="App Windows"), Layer.L)
    profile.bind_button(Button.DPAD_LEFT, InputAction(ActionType.DESKTOP_LEFT, label="Desktop Left"), Layer.L)
    profile.bind_button(Button.DPAD_RIGHT, InputAction(ActionType.DESKTOP_RIGHT, label="Desktop Right"), Layer.L)

    # ZL + L Held (System / Media Layer)
    profile.bind_button(Button.X, InputAction(ActionType.MINIMIZE_WINDOW, label="Minimize"), Layer.ZL_L)
    profile.bind_button(Button.Y, InputAction(ActionType.TAB_PREV, label="Prev Tab"), Layer.ZL_L)
    profile.bind_button(Button.DPAD_UP, InputAction(ActionType.BRIGHTNESS_UP, label="Bright +"), Layer.ZL_L)
    profile.bind_button(Button.DPAD_DOWN, InputAction(ActionType.BRIGHTNESS_DOWN, label="Bright -"), Layer.ZL_L)
    profile.bind_button(Button.L3, InputAction(ActionType.PLAY_PAUSE, label="Play/Pause"), Layer.ZL_L)
    profile.bind_stick_zone("left", "up", InputAction(ActionType.VOLUME_UP, label="Vol +"), Layer.ZL_L)
    profile.bind_stick_zone("left", "down", InputAction(ActionType.VOLUME_DOWN, label="Vol -"), Layer.ZL_L)
    profile.bind_stick_zone("left", "left", InputAction(ActionType.MEDIA_PREV, label="Prev Track"), Layer.ZL_L)
    profile.bind_stick_zone("left", "right", InputAction(ActionType.MEDIA_NEXT, label="Next Track"), Layer.ZL_L)

    # Stick roles per layer
    profile.bind_stick_mode("left", Layer.BASE, StickMode.SCROLL)
    profile.bind_stick_mode("right", Layer.BASE, StickMode.POINTER)
    profile.bind_stick_mode("left", Layer.ZL, StickMode.CMD_SCROLL)
    profile.bind_stick_mode("right", Layer.ZL, StickMode.POINTER)
    profile.bind_stick_mode("left", Layer.L, StickMode.TEXT_ARROWS)
    profile.bind_stick_mode("right", Layer.L, StickMode.POINTER)
    profile.bind_stick_mode("left", Layer.ZL_L, StickMode.ZONES)
    profile.bind_stick_mode("right", Layer.ZL_L, StickMode.POINTER)

    return profile


BUILTIN_PROFILES: dict[str, tuple[str, Callable[[], MappingProfile]]] = {
    "default": ("Default (4-Layer: ZL / ZR)", default_mapping_profile),
    "modifier_first": ("Modifier-First (ZL=⌘ · L=⌃ · R=Click)", modifier_first_mapping_profile),
}


def create_profile(profile_id: str) -> MappingProfile:
    """Instantiate a built-in MappingProfile by ID, falling back to 'default'."""
    entry = BUILTIN_PROFILES.get(profile_id)
    if entry is None:
        return default_mapping_profile()
    return entry[1]()


DPAD_PRESETS: list[tuple[str, dict[Button, ActionType]]] = [
    (
        "Spaces & Mission Control",
        {
            Button.DPAD_UP: ActionType.MISSION_CONTROL,
            Button.DPAD_DOWN: ActionType.APP_WINDOWS,
            Button.DPAD_LEFT: ActionType.DESKTOP_LEFT,
            Button.DPAD_RIGHT: ActionType.DESKTOP_RIGHT,
        },
    ),
    (
        "Tabs & Zoom",
        {
            Button.DPAD_UP: ActionType.ZOOM_IN,
            Button.DPAD_DOWN: ActionType.ZOOM_OUT,
            Button.DPAD_LEFT: ActionType.TAB_PREV,
            Button.DPAD_RIGHT: ActionType.TAB_NEXT,
        },
    ),
    (
        "Arrow Keys (Text Nav)",
        {
            Button.DPAD_UP: ActionType.ARROW_UP,
            Button.DPAD_DOWN: ActionType.ARROW_DOWN,
            Button.DPAD_LEFT: ActionType.ARROW_LEFT,
            Button.DPAD_RIGHT: ActionType.ARROW_RIGHT,
        },
    ),
    (
        "Cmd + Arrows (Line / Page)",
        {
            Button.DPAD_UP: ActionType.CMD_ARROW_UP,
            Button.DPAD_DOWN: ActionType.CMD_ARROW_DOWN,
            Button.DPAD_LEFT: ActionType.CMD_ARROW_LEFT,
            Button.DPAD_RIGHT: ActionType.CMD_ARROW_RIGHT,
        },
    ),
    (
        "Media (Volume & Track)",
        {
            Button.DPAD_UP: ActionType.VOLUME_UP,
            Button.DPAD_DOWN: ActionType.VOLUME_DOWN,
            Button.DPAD_LEFT: ActionType.MEDIA_PREV,
            Button.DPAD_RIGHT: ActionType.MEDIA_NEXT,
        },
    ),
    (
        "Brightness & Track",
        {
            Button.DPAD_UP: ActionType.BRIGHTNESS_UP,
            Button.DPAD_DOWN: ActionType.BRIGHTNESS_DOWN,
            Button.DPAD_LEFT: ActionType.MEDIA_PREV,
            Button.DPAD_RIGHT: ActionType.MEDIA_NEXT,
        },
    ),
]


def detect_dpad_preset(profile: MappingProfile, layer: Layer) -> str | None:
    """Return the matching DPAD_PRESETS name for `layer`, or None if customized."""
    current = {
        btn: (profile.button_press[ButtonTrigger(btn, layer)].action
              if ButtonTrigger(btn, layer) in profile.button_press
              else ActionType.UNASSIGNED)
        for btn in (Button.DPAD_UP, Button.DPAD_DOWN, Button.DPAD_LEFT, Button.DPAD_RIGHT)
    }
    for name, mapping in DPAD_PRESETS:
        if current == mapping:
            return name
    return None


def apply_dpad_preset(profile: MappingProfile, layer: Layer, preset_name: str) -> bool:
    """Assign all 4 D-Pad directions on `layer` from a named DPAD_PRESETS entry."""
    mapping = next((m for name, m in DPAD_PRESETS if name == preset_name), None)
    if mapping is None:
        return False
    labels = {at: title for title, at in ASSIGNABLE_ACTIONS}
    for btn, at in mapping.items():
        profile.bind_button(btn, InputAction(action=at, label=labels.get(at, at.name)), layer=layer)
    return True


def format_chord_name(buttons: frozenset[Button]) -> str:
    """Format a multi-button chord like 'X + Y'."""
    return " + ".join(sorted(b.name for b in buttons))


def _action_signature(act: InputAction) -> tuple[object, ...] | None:
    if act.action == ActionType.UNASSIGNED:
        return None
    if act.action == ActionType.KEY_SHORTCUT and act.shortcut is not None:
        return ("shortcut", act.shortcut.keycode, act.shortcut.modifiers)
    if act.action == ActionType.OPEN_APP:
        return ("app", act.app_name.lower())
    return ("action", act.action)


def find_mapping_conflicts(
    profile: MappingProfile, layer: Layer
) -> dict[ButtonTrigger | frozenset[Button], str]:
    """Flag triggers on the same layer that map to the same action or keyboard shortcut."""
    groups: dict[tuple[object, ...], list[tuple[ButtonTrigger | frozenset[Button], str]]] = {}

    for trig, act in profile.button_press.items():
        if trig.layer != layer:
            continue
        sig = _action_signature(act)
        if sig is not None:
            groups.setdefault(sig, []).append((trig, trig.button.name))

    if layer == Layer.BASE:
        for chord, act in profile.chords.items():
            sig = _action_signature(act)
            if sig is not None:
                groups.setdefault(sig, []).append((chord, format_chord_name(chord)))

    conflicts: dict[ButtonTrigger | frozenset[Button], str] = {}
    for entries in groups.values():
        if len(entries) < 2:
            continue
        for key, _name in entries:
            others = [other_name for other_key, other_name in entries if other_key != key]
            if others:
                conflicts[key] = f"Duplicate of {', '.join(others)}"
    return conflicts
