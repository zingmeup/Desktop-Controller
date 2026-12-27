"""macOS Menu Bar status item and dropdown controls."""

from __future__ import annotations

from dataclasses import dataclass

import AppKit
import Foundation
import objc


@dataclass
class MenuBarState:
    """Live state displayed in the macOS Menu Bar."""

    connected: bool = False
    paused: bool = False
    calibrating: bool = False
    accessibility_trusted: bool = True
    sensitivity: float = 16.0
    gyro_enabled: bool = True
    flip_x: bool = False
    flip_y: bool = False
    rumble_enabled: bool = True
    battery_level: int = 8
    last_action: str = ""


class _MenuTarget(Foundation.NSObject):
    def initWithQueue_(self, queue: list[str]):
        self = objc.super(_MenuTarget, self).init()
        if self is None:
            return None
        self.queue = queue
        return self

    @objc.IBAction
    def onTogglePause_(self, sender) -> None:
        self.queue.append("toggle_pause")

    @objc.IBAction
    def onRecalibrate_(self, sender) -> None:
        self.queue.append("recalibrate")

    @objc.IBAction
    def onToggleRumble_(self, sender) -> None:
        self.queue.append("toggle_rumble")

    @objc.IBAction
    def onToggleGyro_(self, sender) -> None:
        self.queue.append("toggle_gyro")

    @objc.IBAction
    def onRequestAccess_(self, sender) -> None:
        self.queue.append("request_access")

    @objc.IBAction
    def onOpenSettings_(self, sender) -> None:
        self.queue.append("open_settings")

    @objc.IBAction
    def onQuit_(self, sender) -> None:
        self.queue.append("quit")


class MenuBarController:
    """Manages the NSStatusItem and its dropdown menu."""

    def __init__(self, command_queue: list[str]) -> None:
        self._queue = command_queue
        self._target = _MenuTarget.alloc().initWithQueue_(command_queue)

        status_bar = AppKit.NSStatusBar.systemStatusBar()
        self._item = status_bar.statusItemWithLength_(AppKit.NSVariableStatusItemLength)
        self._menu = AppKit.NSMenu.alloc().init()
        self._item.setMenu_(self._menu)

        self._status_line = self._make_disabled_item("Status: Starting…")
        self._last_action_line = self._make_disabled_item("Last action: —")
        self._access_item = self._make_item("Grant Accessibility Access…", "onRequestAccess:")
        self._pause_item = self._make_item("Pause Controller (Home)", "onTogglePause:")
        self._cal_item = self._make_item("Recalibrate Gyro (L3 + R3)", "onRecalibrate:")
        self._gyro_toggle = self._make_item("Gyroscope Pointing", "onToggleGyro:")
        self._rumble = self._make_item("Tactile Rumble Feedback", "onToggleRumble:")
        self._settings = self._make_item("Settings…", "onOpenSettings:")
        self._quit = self._make_item("Quit Desktop Controller", "onQuit:")

        for entry in (
            self._status_line,
            self._last_action_line,
            None,
            self._access_item,
            self._pause_item,
            self._cal_item,
            None,
            self._gyro_toggle,
            self._rumble,
            None,
            self._settings,
            self._quit,
        ):
            if entry is None:
                self._menu.addItem_(AppKit.NSMenuItem.separatorItem())
            else:
                self._menu.addItem_(entry)

    def _make_item(self, title: str, action: str) -> AppKit.NSMenuItem:
        item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, "")
        item.setTarget_(self._target)
        return item

    @staticmethod
    def _make_disabled_item(title: str) -> AppKit.NSMenuItem:
        item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
        item.setEnabled_(False)
        return item

    @staticmethod
    def _symbol_image(symbol_name: str) -> AppKit.NSImage | None:
        img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol_name, None)
        if img is None:
            return None
        cfg = AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(
            13.5, AppKit.NSFontWeightMedium
        )
        styled = img.imageWithSymbolConfiguration_(cfg) if cfg is not None else img
        styled.setTemplate_(True)
        return styled

    def update(self, state: MenuBarState) -> None:
        is_active = state.connected and not state.paused
        symbol = "gamecontroller.fill" if is_active else "gamecontroller"

        btn = self._item.button()
        if btn is not None:
            btn.setImage_(self._symbol_image(symbol))
            btn.setTitle_("")

        conn_str = "Connected" if state.connected else "Searching for Controller…"
        self._status_line.setTitle_(f"Pad: {conn_str}  (Bat {state.battery_level}/8)")
        self._last_action_line.setTitle_(f"Last: {state.last_action or '—'}")
        self._access_item.setHidden_(state.accessibility_trusted)
        self._pause_item.setTitle_(
            "Resume Controller (Home)" if state.paused else "Pause Controller (Home)"
        )
        self._gyro_toggle.setState_(
            AppKit.NSControlStateValueOn if state.gyro_enabled else AppKit.NSControlStateValueOff
        )
        self._rumble.setState_(
            AppKit.NSControlStateValueOn if state.rumble_enabled else AppKit.NSControlStateValueOff
        )
