"""Shared Cocoa UI primitives, constants, and menu helpers for settings panels."""

from __future__ import annotations

import AppKit

from desktop_controller.bindings import ASSIGNABLE_ACTION_GROUPS, KEYCODES
from desktop_controller.macos_input import get_dictation_hotkey
from desktop_controller.types import ActionType, Button, InputAction, StickMode

STICK_MODES: list[tuple[str, StickMode]] = [
    ("None", StickMode.NONE),
    ("Pointer", StickMode.POINTER),
    ("Scroll", StickMode.SCROLL),
    ("Cmd + Scroll (Zoom)", StickMode.CMD_SCROLL),
    ("Text Arrows", StickMode.TEXT_ARROWS),
    ("Zones (4-Way Actions)", StickMode.ZONES),
]

ACTION_SHORTCUT_HINTS: dict[ActionType, str] = {
    ActionType.UNASSIGNED: "—",
    ActionType.LEFT_CLICK: "Mouse Left",
    ActionType.CMD_LEFT_CLICK: "Cmd + Click",
    ActionType.RIGHT_CLICK: "Mouse Right",
    ActionType.ENTER: "Return",
    ActionType.ESCAPE: "Esc",
    ActionType.SPACE: "Space",
    ActionType.TAB: "Tab",
    ActionType.SPOTLIGHT: "Cmd + Space",
    ActionType.APP_SWITCHER: "Cmd + Tab",
    ActionType.CYCLE_APP_WINDOWS: "Cmd + ~",
    ActionType.ZOOM_IN: "Cmd + =",
    ActionType.ZOOM_OUT: "Cmd + -",
    ActionType.RECENTER_CURSOR: "Display Center",
    ActionType.NEXT_SCREEN: "Next Display",
    ActionType.RECALIBRATE_GYRO: "Zero Gyro",
    ActionType.QUICK_ORB_TOGGLE: "Action Orb",
    ActionType.QUICK_KEY_ORB_TOGGLE: "Key Orb",
    ActionType.TOGGLE_PAUSE: "Pause / Resume",
    ActionType.PLAY_PAUSE: "Media Play",
    ActionType.VOLUME_UP: "Media Vol +",
    ActionType.VOLUME_DOWN: "Media Vol -",
    ActionType.MUTE_AUDIO: "Media Mute",
    ActionType.MEDIA_PREV: "Media Prev",
    ActionType.MEDIA_NEXT: "Media Next",
    ActionType.BRIGHTNESS_UP: "Bright +",
    ActionType.BRIGHTNESS_DOWN: "Bright -",
    ActionType.NEW_TAB: "Cmd + T",
    ActionType.CLOSE_TAB: "Cmd + W",
    ActionType.MINIMIZE_WINDOW: "Cmd + M",
    ActionType.MAXIMIZE_WINDOW: "Ctrl + Cmd + F",
    ActionType.CLOSE_WINDOW: "Cmd + Shift + W",
    ActionType.TOGGLE_GYRO: "Toggle Gyro",
    ActionType.OPEN_SETTINGS: "App Settings",
    ActionType.TAB_PREV: "Ctrl + Shift + Tab",
    ActionType.TAB_NEXT: "Ctrl + Tab",
    ActionType.APP_BACK: "Cmd + [",
    ActionType.APP_FORWARD: "Cmd + ]",
    ActionType.DESKTOP_LEFT: "Ctrl + Left",
    ActionType.DESKTOP_RIGHT: "Ctrl + Right",
    ActionType.MISSION_CONTROL: "Ctrl + ↑",
    ActionType.APP_WINDOWS: "Ctrl + ↓",
    ActionType.SHOW_DESKTOP: "CoreDock",
    ActionType.PAGE_UP: "Fn + Up",
    ActionType.PAGE_DOWN: "Fn + Down",
    ActionType.CMD_ARROW_UP: "Cmd + Up",
    ActionType.CMD_ARROW_DOWN: "Cmd + Down",
    ActionType.CMD_ARROW_LEFT: "Cmd + Left",
    ActionType.CMD_ARROW_RIGHT: "Cmd + Right",
}

STICK_MODE_HINTS: dict[StickMode, str] = {
    StickMode.NONE: "—",
    StickMode.POINTER: "Cursor Delta",
    StickMode.SCROLL: "2D Scroll",
    StickMode.CMD_SCROLL: "Cmd + Scroll",
    StickMode.TEXT_ARROWS: "Arrow Keys",
    StickMode.ZONES: "4-Way Actions",
}

BUTTON_DISPLAY_NAMES: dict[Button, str] = {
    Button.A: "A",
    Button.B: "B",
    Button.X: "X",
    Button.Y: "Y",
    Button.L: "L Bumper",
    Button.R: "R Bumper",
    Button.ZR: "ZR Trigger",
    Button.ZL: "ZL Trigger",
    Button.L3: "L3 (Left Stick)",
    Button.R3: "R3 (Right Stick)",
    Button.DPAD_UP: "D-Pad Up",
    Button.DPAD_DOWN: "D-Pad Down",
    Button.DPAD_LEFT: "D-Pad Left",
    Button.DPAD_RIGHT: "D-Pad Right",
    Button.MINUS: "− (View)",
    Button.PLUS: "+ (Menu)",
    Button.HOME: "Home",
    Button.CAPTURE: "Capture",
}

FACE_SHOULDER_BUTTONS = [
    Button.A,
    Button.B,
    Button.X,
    Button.Y,
    Button.L,
    Button.R,
    Button.ZR,
    Button.L3,
    Button.R3,
]

DPAD_BUTTONS = [
    Button.DPAD_UP,
    Button.DPAD_DOWN,
    Button.DPAD_LEFT,
    Button.DPAD_RIGHT,
]

SYSTEM_BUTTONS = [
    Button.MINUS,
    Button.PLUS,
    Button.HOME,
    Button.CAPTURE,
]


def format_dictation_hotkey() -> str:
    """Format the user's macOS Dictation shortcut for display."""
    vk, flags = get_dictation_hotkey()
    parts: list[str] = []
    if flags & (1 << 18):
        parts.append("Ctrl")
    if flags & (1 << 19):
        parts.append("Option")
    if flags & (1 << 17):
        parts.append("Shift")
    if flags & (1 << 20):
        parts.append("Cmd")
    key_name = next((k.title() for k, v in KEYCODES.items() if v == vk), f"Key {vk}")
    if key_name == "Escape":
        key_name = "Esc"
    parts.append(key_name)
    return " + ".join(parts)


def action_shortcut_hint(act: InputAction | None) -> str:
    """Return a concise keycap hint string for an InputAction."""
    if act is None:
        return "—"
    if act.action == ActionType.TOGGLE_DICTATION:
        return format_dictation_hotkey()
    return ACTION_SHORTCUT_HINTS.get(act.action, "—")


class FlippedView(AppKit.NSView):
    """Top-left origin NSView so NSScrollView starts at the top."""

    def isFlipped(self) -> bool:
        return True


def section_header(view: AppKit.NSView, title: str, y: float, w: float) -> None:
    """Add a 22pt bold section header at the top of a settings page."""
    lbl = AppKit.NSTextField.labelWithString_(title)
    lbl.setFont_(AppKit.NSFont.systemFontOfSize_weight_(22.0, AppKit.NSFontWeightBold))
    lbl.setFrame_(AppKit.NSMakeRect(28.0, y, w - 56.0, 28.0))
    view.addSubview_(lbl)


def group_title(view: AppKit.NSView, title: str, y: float, w: float) -> None:
    """Add a 12pt semibold group title above a card."""
    lbl = AppKit.NSTextField.labelWithString_(title)
    lbl.setFont_(AppKit.NSFont.systemFontOfSize_weight_(12.0, AppKit.NSFontWeightSemibold))
    lbl.setTextColor_(AppKit.NSColor.secondaryLabelColor())
    lbl.setFrame_(AppKit.NSMakeRect(30.0, y, w - 60.0, 18.0))
    view.addSubview_(lbl)


def make_card(view: AppKit.NSView, x: float, y: float, w: float, h: float) -> AppKit.NSBox:
    """Create a rounded macOS grouped card container."""
    box = AppKit.NSBox.alloc().initWithFrame_(AppKit.NSMakeRect(x, y, w, h))
    box.setBoxType_(AppKit.NSBoxCustom)
    box.setCornerRadius_(10.0)
    box.setBorderWidth_(0.8)
    box.setBorderColor_(AppKit.NSColor.separatorColor())
    box.setFillColor_(AppKit.NSColor.controlBackgroundColor().colorWithAlphaComponent_(0.55))
    box.setContentViewMargins_(AppKit.NSMakeSize(0.0, 0.0))
    view.addSubview_(box)
    return box


def add_divider(card: AppKit.NSBox, y: float, w: float) -> None:
    """Add a horizontal 1pt separator inside a card."""
    div = AppKit.NSBox.alloc().initWithFrame_(AppKit.NSMakeRect(16.0, y, w - 32.0, 1.0))
    div.setBoxType_(AppKit.NSBoxSeparator)
    card.addSubview_(div)


def add_keycap_pill(parent: AppKit.NSView, x: float, y: float, w: float, text: str) -> None:
    """Render a compact keycap hint pill or em-dash."""
    if text == "—":
        lbl = AppKit.NSTextField.labelWithString_("—")
        lbl.setFont_(AppKit.NSFont.systemFontOfSize_(11.5))
        lbl.setTextColor_(AppKit.NSColor.tertiaryLabelColor())
        lbl.setFrame_(AppKit.NSMakeRect(x + 4.0, y + 3.0, w - 8.0, 18.0))
        parent.addSubview_(lbl)
        return
    pill = AppKit.NSBox.alloc().initWithFrame_(AppKit.NSMakeRect(x, y, w, 22.0))
    pill.setBoxType_(AppKit.NSBoxCustom)
    pill.setCornerRadius_(5.0)
    pill.setBorderWidth_(0.6)
    pill.setBorderColor_(AppKit.NSColor.separatorColor())
    pill.setFillColor_(AppKit.NSColor.quaternaryLabelColor().colorWithAlphaComponent_(0.16))
    pill.setContentViewMargins_(AppKit.NSMakeSize(0.0, 0.0))
    lbl = AppKit.NSTextField.labelWithString_(text)
    lbl.setFont_(
        AppKit.NSFont.monospacedDigitSystemFontOfSize_weight_(11.0, AppKit.NSFontWeightMedium)
    )
    lbl.setTextColor_(AppKit.NSColor.secondaryLabelColor())
    lbl.setAlignment_(AppKit.NSTextAlignmentCenter)
    lbl.setLineBreakMode_(AppKit.NSLineBreakByTruncatingTail)
    lbl.setFrame_(AppKit.NSMakeRect(4.0, 3.0, w - 8.0, 16.0))
    pill.addSubview_(lbl)
    parent.addSubview_(pill)


def style_icon_button(btn: AppKit.NSButton, symbol_name: str) -> None:
    """Apply a template SF Symbol icon to an NSButton."""
    img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol_name, None)
    if img is not None:
        cfg = AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(
            15.0, AppKit.NSFontWeightMedium
        )
        styled = img.imageWithSymbolConfiguration_(cfg) if cfg is not None else img
        styled.setTemplate_(True)
        btn.setImage_(styled)


def populate_action_popup(
    popup: AppKit.NSPopUpButton,
    target: object,
    action_sel: str = "onMappingPopupChanged:",
    top_items: tuple[tuple[str, ActionType], ...] = (
        ("Unassigned", ActionType.UNASSIGNED),
        ("Custom Shortcut…", ActionType.KEY_SHORTCUT),
    ),
    exclude_actions: frozenset[ActionType] = frozenset(),
) -> None:
    """Populate an NSPopUpButton with grouped action submenus."""
    menu = AppKit.NSMenu.alloc().initWithTitle_("")
    for title, at in top_items:
        item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
        item.setRepresentedObject_((popup, at.name))
        menu.addItem_(item)
    menu.addItem_(AppKit.NSMenuItem.separatorItem())

    for group_title_str, group_items in ASSIGNABLE_ACTION_GROUPS:
        filtered = [(t, at) for t, at in group_items if at not in exclude_actions]
        if not filtered:
            continue
        parent_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            group_title_str, None, ""
        )
        sub = AppKit.NSMenu.alloc().initWithTitle_(group_title_str)
        for title, at in filtered:
            leaf = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                title, action_sel, ""
            )
            leaf.setTarget_(target)
            leaf.setRepresentedObject_((popup, at.name))
            sub.addItem_(leaf)
        parent_item.setSubmenu_(sub)
        menu.addItem_(parent_item)
    popup.setMenu_(menu)


def find_menu_item_for_action(
    menu: AppKit.NSMenu | None, action_name: str
) -> AppKit.NSMenuItem | None:
    """Recursively locate the NSMenuItem whose representedObject matches action_name."""
    if menu is None:
        return None
    for item in menu.itemArray():
        rep = item.representedObject()
        if isinstance(rep, tuple) and len(rep) == 2 and rep[1] == action_name:
            return item
        if item.hasSubmenu():
            found = find_menu_item_for_action(item.submenu(), action_name)
            if found is not None:
                return found
    return None
