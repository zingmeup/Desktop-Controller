"""Native macOS Quartz / CoreGraphics, CoreDock, Media Key & Dictation Dispatcher."""

from __future__ import annotations

import contextlib
import ctypes
import ctypes.util
import subprocess
import time
from collections.abc import Iterable

import AppKit
import Foundation
import objc
import Quartz

from desktop_controller.types import ActionType, InputAction, ShortcutSpec


def _load_core_dock() -> ctypes.CDLL | None:
    """Load ApplicationServices for direct CoreDockSendNotification calls."""
    try:
        path = ctypes.util.find_library("ApplicationServices")
        if not path:
            path = "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
        lib = ctypes.cdll.LoadLibrary(path)
        lib.CoreDockSendNotification.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        lib.CoreDockSendNotification.restype = ctypes.c_int
        return lib
    except Exception:
        return None


_CORE_DOCK_LIB = _load_core_dock()


def send_dock_notification(notification_name: str) -> bool:
    """Trigger native macOS Dock actions (Mission Control, App Windows, Show Desktop)."""
    if _CORE_DOCK_LIB is None:
        return False
    try:
        cf_str = Foundation.CFStringCreateWithCString(
            None, notification_name.encode("utf-8"), Foundation.kCFStringEncodingUTF8
        )
        res = _CORE_DOCK_LIB.CoreDockSendNotification(ctypes.c_void_p(objc.pyobjc_id(cf_str)), None)
        return bool(res == 0)
    except Exception:
        return False


def has_post_event_access() -> bool:
    """Return True if macOS Accessibility / CGEventPost permission is granted."""
    preflight = getattr(Quartz, "CGPreflightPostEventAccess", None)
    if preflight is None:
        return True
    try:
        return bool(preflight())
    except Exception:
        return True


def request_post_event_access() -> bool:
    """Prompt macOS to grant Accessibility / CGEventPost permission if not yet trusted."""
    if has_post_event_access():
        return True
    req = getattr(Quartz, "CGRequestPostEventAccess", None)
    if req is not None:
        with contextlib.suppress(Exception):
            return bool(req())
    return False


def get_dictation_hotkey() -> tuple[int, int]:
    """Read macOS built-in Dictation hotkey (virtualKey, cg_modifier_flags)."""
    with contextlib.suppress(Exception):
        val = Foundation.CFPreferencesCopyAppValue(
            "CustomizedDictationHotKey",
            "com.apple.speech.recognition.AppleSpeechRecognition.prefs",
        )
        if val is not None:
            vk = int(val.get("virtualKey", 53))
            raw_mods = int(val.get("modifiers", 524288))
            cg_flags = 0
            if raw_mods & (1 << 17):
                cg_flags |= Quartz.kCGEventFlagMaskShift
            if raw_mods & (1 << 18):
                cg_flags |= Quartz.kCGEventFlagMaskControl
            if raw_mods & (1 << 19):
                cg_flags |= Quartz.kCGEventFlagMaskAlternate
            if raw_mods & (1 << 20):
                cg_flags |= Quartz.kCGEventFlagMaskCommand
            return (vk, cg_flags)
    return (53, Quartz.kCGEventFlagMaskAlternate)


def get_cursor_position() -> tuple[float, float]:
    """Return current global mouse cursor (x, y) in Quartz screen coordinates."""
    ev = Quartz.CGEventCreate(None)
    pt = Quartz.CGEventGetLocation(ev)
    return (float(pt.x), float(pt.y))


def _active_display_bounds() -> list[tuple[float, float, float, float]]:
    """Return [(x, y, w, h), ...] for all active displays in Quartz coordinates."""
    err, ids, count = Quartz.CGGetActiveDisplayList(16, None, None)
    if err != 0 or count == 0:
        main_id = Quartz.CGMainDisplayID()
        w = float(Quartz.CGDisplayPixelsWide(main_id))
        h = float(Quartz.CGDisplayPixelsHigh(main_id))
        return [(0.0, 0.0, w, h)]
    bounds: list[tuple[float, float, float, float]] = []
    for did in ids[:count]:
        r = Quartz.CGDisplayBounds(did)
        bounds.append((float(r.origin.x), float(r.origin.y), float(r.size.width), float(r.size.height)))
    return bounds


def _display_index_for_point(
    pt: tuple[float, float], displays: list[tuple[float, float, float, float]]
) -> int:
    x, y = pt
    for idx, (dx, dy, dw, dh) in enumerate(displays):
        if dx <= x < dx + dw and dy <= y < dy + dh:
            return idx
    return 0


def active_display_frame() -> tuple[float, float, float, float]:
    """Return (x, y, w, h) in AppKit/NSScreen coordinates for the display holding the cursor."""
    pt = get_cursor_position()
    displays = _active_display_bounds()
    idx = _display_index_for_point(pt, displays)
    main_h = displays[0][3]
    qx, qy, qw, qh = displays[idx]
    return (qx, main_h - (qy + qh), qw, qh)


def clamp_to_displays(x: float, y: float) -> tuple[float, float]:
    """Clamp (x, y) to the bounding box of active macOS displays."""
    displays = _active_display_bounds()
    min_x = min(d[0] for d in displays)
    min_y = min(d[1] for d in displays)
    max_x = max(d[0] + d[2] - 1.0 for d in displays)
    max_y = max(d[1] + d[3] - 1.0 for d in displays)
    return (max(min_x, min(max_x, x)), max(min_y, min(max_y, y)))


def _shortcut_flags(spec: ShortcutSpec) -> int:
    flag_map = {
        "cmd": Quartz.kCGEventFlagMaskCommand,
        "ctrl": Quartz.kCGEventFlagMaskControl,
        "alt": Quartz.kCGEventFlagMaskAlternate,
        "shift": Quartz.kCGEventFlagMaskShift,
        "fn": Quartz.kCGEventFlagMaskSecondaryFn,
    }
    flags = 0
    for mod in spec.modifiers:
        flags |= flag_map.get(mod, 0)
    return flags


_CMD = Quartz.kCGEventFlagMaskCommand
_CTRL = Quartz.kCGEventFlagMaskControl
_SHIFT = Quartz.kCGEventFlagMaskShift
_FN = Quartz.kCGEventFlagMaskSecondaryFn
_ARROW_FLAGS = _CTRL | _FN | Quartz.kCGEventFlagMaskNumericPad

_KEY_SHORTCUT_TABLE: dict[ActionType, tuple[int, int]] = {
    ActionType.DESKTOP_LEFT: (123, _ARROW_FLAGS),
    ActionType.DESKTOP_RIGHT: (124, _ARROW_FLAGS),
    ActionType.TAB_PREV: (48, _CTRL | _SHIFT),
    ActionType.TAB_NEXT: (48, _CTRL),
    ActionType.APP_BACK: (33, _CMD),
    ActionType.APP_FORWARD: (30, _CMD),
    ActionType.NEW_TAB: (17, _CMD),
    ActionType.CLOSE_TAB: (13, _CMD),
    ActionType.MINIMIZE_WINDOW: (46, _CMD),
    ActionType.MAXIMIZE_WINDOW: (3, _CMD | _CTRL),
    ActionType.CLOSE_WINDOW: (13, _CMD | _SHIFT),
    ActionType.CYCLE_APP_WINDOWS: (50, _CMD),
    ActionType.ZOOM_IN: (24, _CMD),
    ActionType.ZOOM_OUT: (27, _CMD),
    ActionType.ENTER: (36, 0),
    ActionType.ESCAPE: (53, 0),
    ActionType.SPACE: (49, 0),
    ActionType.TAB: (48, 0),
    ActionType.SPOTLIGHT: (49, _CMD),
    ActionType.PAGE_UP: (116, _FN),
    ActionType.PAGE_DOWN: (121, _FN),
    ActionType.ARROW_UP: (126, 0),
    ActionType.ARROW_DOWN: (125, 0),
    ActionType.ARROW_LEFT: (123, 0),
    ActionType.ARROW_RIGHT: (124, 0),
    ActionType.CMD_ARROW_UP: (126, _CMD),
    ActionType.CMD_ARROW_DOWN: (125, _CMD),
    ActionType.CMD_ARROW_LEFT: (123, _CMD),
    ActionType.CMD_ARROW_RIGHT: (124, _CMD),
}

_MEDIA_KEY_TABLE: dict[ActionType, int] = {
    ActionType.VOLUME_UP: 0,
    ActionType.VOLUME_DOWN: 1,
    ActionType.BRIGHTNESS_UP: 2,
    ActionType.BRIGHTNESS_DOWN: 3,
    ActionType.MUTE_AUDIO: 7,
    ActionType.PLAY_PAUSE: 16,
    ActionType.MEDIA_NEXT: 17,
    ActionType.MEDIA_PREV: 18,
}


class MacOSInputController:
    """Dispatches mouse, scroll, keyboard shortcut, media/brightness, and dictation actions."""

    _VK_CMD = 55
    _VK_TAB = 48
    _VK_SHIFT = 56
    _VK_OPT = 58
    _VK_CTRL = 59
    _VK_DOWN = 125
    _VK_UP = 126

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._is_left_down = False
        self._app_switcher_cmd_held = False
        self._dictation_hotkey = get_dictation_hotkey()

    def _post_mouse_event(
        self,
        event_type: int,
        xy: tuple[float, float],
        button: int = Quartz.kCGMouseButtonLeft,
        click_state: int = 1,
    ) -> None:
        if not self.enabled:
            return
        pt = Quartz.CGPointMake(float(xy[0]), float(xy[1]))
        ev = Quartz.CGEventCreateMouseEvent(None, event_type, pt, button)
        if click_state > 1:
            Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventClickState, int(click_state))
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)

    def _move_cursor_to(self, xy: tuple[float, float]) -> None:
        ev_type = (
            Quartz.kCGEventLeftMouseDragged
            if self._is_left_down
            else Quartz.kCGEventMouseMoved
        )
        self._post_mouse_event(ev_type, xy)

    def _modifier_keycodes(self, modifier_flags: int) -> list[int]:
        mod_keycodes: list[int] = []
        if modifier_flags & _CTRL:
            mod_keycodes.append(self._VK_CTRL)
        if modifier_flags & Quartz.kCGEventFlagMaskAlternate:
            mod_keycodes.append(self._VK_OPT)
        if modifier_flags & _SHIFT:
            mod_keycodes.append(self._VK_SHIFT)
        if modifier_flags & _CMD:
            mod_keycodes.append(self._VK_CMD)
        return mod_keycodes

    def _post_mouse_click(self, mouse_button: str, modifier_flags: int = 0) -> None:
        """Send a mouse click (left/right/middle) at the cursor with optional modifier flags."""
        if not self.enabled:
            return
        mapping = {
            "left": (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp, Quartz.kCGMouseButtonLeft),
            "right": (Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp, Quartz.kCGMouseButtonRight),
            "middle": (Quartz.kCGEventOtherMouseDown, Quartz.kCGEventOtherMouseUp, Quartz.kCGMouseButtonCenter),
        }
        entry = mapping.get(mouse_button)
        if entry is None:
            return
        down_t, up_t, cg_btn = entry
        pos = get_cursor_position()
        src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
        mod_keycodes = self._modifier_keycodes(modifier_flags)
        for mk in mod_keycodes:
            ev = Quartz.CGEventCreateKeyboardEvent(src, mk, True)
            Quartz.CGEventSetFlags(ev, modifier_flags)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        if mod_keycodes:
            time.sleep(0.006)
        for ev_type in (down_t, up_t):
            ev = Quartz.CGEventCreateMouseEvent(src, ev_type, pos, cg_btn)
            if modifier_flags:
                Quartz.CGEventSetFlags(ev, modifier_flags)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
            if ev_type == down_t:
                time.sleep(0.006)
        if mod_keycodes:
            time.sleep(0.006)
            for mk in reversed(mod_keycodes):
                ev = Quartz.CGEventCreateKeyboardEvent(src, mk, False)
                Quartz.CGEventSetFlags(ev, 0)
                Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)

    def _post_key(self, keycode: int, modifier_flags: int = 0) -> None:
        """Send a key press+release with optional modifier flags."""
        if not self.enabled:
            return
        src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
        mod_keycodes = self._modifier_keycodes(modifier_flags)

        for mk in mod_keycodes:
            ev = Quartz.CGEventCreateKeyboardEvent(src, mk, True)
            Quartz.CGEventSetFlags(ev, modifier_flags)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        if mod_keycodes:
            time.sleep(0.006)

        for is_down in (True, False):
            ev = Quartz.CGEventCreateKeyboardEvent(src, int(keycode), is_down)
            Quartz.CGEventSetFlags(ev, modifier_flags)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
            if is_down:
                time.sleep(0.006)

        if mod_keycodes:
            time.sleep(0.006)
            for mk in reversed(mod_keycodes):
                ev = Quartz.CGEventCreateKeyboardEvent(src, mk, False)
                Quartz.CGEventSetFlags(ev, 0)
                Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)

    def _post_media_key(self, nx_key: int) -> None:
        """Send macOS media/brightness key via NSEvent NSSystemDefined."""
        if not self.enabled:
            return
        for state in (0xA, 0xB):
            data1 = (nx_key << 16) | (state << 8)
            ev = AppKit.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                AppKit.NSSystemDefined,
                AppKit.NSPoint(0, 0),
                0xA00 if state == 0xA else 0xB00,
                0,
                0,
                None,
                8,
                data1,
                -1,
            )
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev.CGEvent())

    def execute_actions(self, actions: Iterable[InputAction]) -> None:
        """Execute a batch of InputActions on macOS."""
        if not self.enabled:
            return

        for act in actions:
            a = act.action
            if a in _KEY_SHORTCUT_TABLE:
                vk, flags = _KEY_SHORTCUT_TABLE[a]
                self._post_key(vk, flags)
            elif a in _MEDIA_KEY_TABLE:
                self._post_media_key(_MEDIA_KEY_TABLE[a])
            elif a == ActionType.MOVE_DELTA:
                dx, dy = act.delta_xy
                cx, cy = get_cursor_position()
                self._move_cursor_to(clamp_to_displays(cx + dx, cy + dy))
            elif a == ActionType.RECENTER_CURSOR:
                displays = _active_display_bounds()
                idx = _display_index_for_point(get_cursor_position(), displays)
                dx, dy, dw, dh = displays[idx]
                self._move_cursor_to((dx + dw * 0.5, dy + dh * 0.5))
            elif a == ActionType.NEXT_SCREEN:
                displays = _active_display_bounds()
                idx = _display_index_for_point(get_cursor_position(), displays)
                dx, dy, dw, dh = displays[(idx + 1) % len(displays)]
                self._move_cursor_to((dx + dw * 0.5, dy + dh * 0.5))
            elif a in (ActionType.LEFT_CLICK, ActionType.CMD_LEFT_CLICK):
                pos = get_cursor_position()
                flags = _CMD if a == ActionType.CMD_LEFT_CLICK else 0
                for mtype in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
                    ev = Quartz.CGEventCreateMouseEvent(
                        None, mtype, pos, Quartz.kCGMouseButtonLeft
                    )
                    if flags:
                        Quartz.CGEventSetFlags(ev, flags)
                    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
                    if mtype == Quartz.kCGEventLeftMouseDown:
                        time.sleep(0.010)
            elif a == ActionType.LEFT_DOWN:
                self._is_left_down = True
                self._post_mouse_event(
                    Quartz.kCGEventLeftMouseDown, get_cursor_position(), Quartz.kCGMouseButtonLeft, 1
                )
            elif a == ActionType.LEFT_UP:
                self._is_left_down = False
                self._post_mouse_event(
                    Quartz.kCGEventLeftMouseUp, get_cursor_position(), Quartz.kCGMouseButtonLeft, 1
                )
            elif a == ActionType.RIGHT_CLICK:
                pos = get_cursor_position()
                self._post_mouse_event(Quartz.kCGEventRightMouseDown, pos, Quartz.kCGMouseButtonRight, 1)
                time.sleep(0.010)
                self._post_mouse_event(Quartz.kCGEventRightMouseUp, pos, Quartz.kCGMouseButtonRight, 1)
            elif a in (ActionType.SCROLL, ActionType.CMD_SCROLL):
                dx, dy = act.scroll_dx_dy
                scroll_ev = Quartz.CGEventCreateScrollWheelEvent(
                    None, Quartz.kCGScrollEventUnitPixel, 2, int(round(dy)), int(round(dx))
                )
                if a == ActionType.CMD_SCROLL:
                    Quartz.CGEventSetFlags(scroll_ev, _CMD)
                Quartz.CGEventPost(Quartz.kCGHIDEventTap, scroll_ev)
            elif a == ActionType.MISSION_CONTROL:
                if not send_dock_notification("com.apple.expose.awake"):
                    self._post_key(self._VK_UP, _ARROW_FLAGS)
            elif a == ActionType.APP_WINDOWS:
                if not send_dock_notification("com.apple.expose.front.awake"):
                    self._post_key(self._VK_DOWN, _ARROW_FLAGS)
            elif a == ActionType.SHOW_DESKTOP:
                send_dock_notification("com.apple.showdesktop.awake")
            elif a == ActionType.APP_SWITCHER:
                src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
                if not self._app_switcher_cmd_held:
                    self._app_switcher_cmd_held = True
                    cmd_down = Quartz.CGEventCreateKeyboardEvent(src, self._VK_CMD, True)
                    Quartz.CGEventSetFlags(cmd_down, _CMD)
                    Quartz.CGEventPost(Quartz.kCGHIDEventTap, cmd_down)
                    time.sleep(0.006)
                for is_down in (True, False):
                    tab_ev = Quartz.CGEventCreateKeyboardEvent(src, self._VK_TAB, is_down)
                    Quartz.CGEventSetFlags(tab_ev, _CMD)
                    Quartz.CGEventPost(Quartz.kCGHIDEventTap, tab_ev)
                    if is_down:
                        time.sleep(0.006)
            elif a == ActionType.APP_SWITCHER_END:
                if self._app_switcher_cmd_held:
                    self._app_switcher_cmd_held = False
                    src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
                    cmd_up = Quartz.CGEventCreateKeyboardEvent(src, self._VK_CMD, False)
                    Quartz.CGEventSetFlags(cmd_up, 0)
                    Quartz.CGEventPost(Quartz.kCGHIDEventTap, cmd_up)
            elif a == ActionType.TOGGLE_DICTATION:
                vk, flags = self._dictation_hotkey
                self._post_key(vk, flags)
            elif a == ActionType.KEY_SHORTCUT and act.shortcut is not None:
                if act.shortcut.mouse_button:
                    self._post_mouse_click(act.shortcut.mouse_button, _shortcut_flags(act.shortcut))
                else:
                    self._post_key(act.shortcut.keycode, _shortcut_flags(act.shortcut))
            elif a == ActionType.OPEN_APP and act.app_name:
                subprocess.Popen(["open", "-a", act.app_name])

    def release_if_pressed(self) -> None:
        """Release left mouse button and held App Switcher Cmd if active."""
        if self._is_left_down:
            self._is_left_down = False
            self._post_mouse_event(
                Quartz.kCGEventLeftMouseUp, get_cursor_position(), Quartz.kCGMouseButtonLeft, 1
            )
        if self._app_switcher_cmd_held:
            self._app_switcher_cmd_held = False
            if self.enabled:
                src = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
                cmd_up = Quartz.CGEventCreateKeyboardEvent(src, self._VK_CMD, False)
                Quartz.CGEventSetFlags(cmd_up, 0)
                Quartz.CGEventPost(Quartz.kCGHIDEventTap, cmd_up)
