"""Main application loop, AppKit menu bar host, and CLI entrypoint."""

from __future__ import annotations

import argparse
import signal
import time

import AppKit
import Foundation
import objc

from desktop_controller.bindings import (
    MappingProfile,
    OrbItem,
    default_orb_items,
    default_quick_key_items,
)
from desktop_controller.config_store import load_settings, save_settings
from desktop_controller.gyro_mouse import GyroMouseEngine
from desktop_controller.hid_pro_controller import ProControllerDevice
from desktop_controller.macos_input import (
    MacOSInputController,
    has_post_event_access,
    request_post_event_access,
)
from desktop_controller.mapper import ControllerMapper
from desktop_controller.menubar import MenuBarController, MenuBarState
from desktop_controller.orb import LiquidGlassOrb
from desktop_controller.settings_window import SettingsWindow
from desktop_controller.types import ActionType, AppConfig, Button, ControllerPacket, InputAction


class JoystickControlRuntime:
    """Coordinates HID polling, gyro pointing, button mapping, and macOS dispatch."""

    def __init__(
        self,
        config: AppConfig,
        profile: MappingProfile | None = None,
        orb_items: list[OrbItem] | None = None,
        quick_key_items: list[OrbItem] | None = None,
        headless: bool = False,
        debug: bool = False,
    ) -> None:
        self.config = config
        self.headless = headless
        self.debug = debug
        self.device = ProControllerDevice()
        self.gyro = GyroMouseEngine(config)
        self.mapper = ControllerMapper(config, profile=profile)
        self.macos = MacOSInputController(enabled=True)
        self.command_queue: list[str] = []
        self.menubar = None if headless else MenuBarController(self.command_queue)
        self._orb_items = orb_items if orb_items is not None else default_orb_items()
        self._quick_key_items = (
            quick_key_items if quick_key_items is not None else default_quick_key_items()
        )
        self._orb_mode = "action"
        self.orb = None if headless else LiquidGlassOrb(self._orb_items)
        if self.orb is not None:
            self.orb.set_tint(self.config.orb_tint)
        self.settings_win = (
            None
            if headless
            else SettingsWindow(
                self.config,
                self.mapper.profile,
                orb_items=self._orb_items,
                quick_key_items=self._quick_key_items,
                on_command=self.command_queue.append,
                on_orb_updated=self._on_orb_updated,
                on_quick_key_updated=self._on_quick_key_updated,
                on_profile_changed=self.mapper.set_profile,
            )
        )
        self._orb_prev_buttons: frozenset[Button] = frozenset()
        self._orb_cycle_zone: str | None = None

        self.paused = False
        self._last_tick = time.monotonic()
        self._last_reconnect_try = 0.0
        self._last_ui_refresh = 0.0
        self._last_action_label = ""
        self._battery = 8
        self._should_quit = False
        self._dbg_last_buttons: frozenset[Button] = frozenset()
        self._dbg_last_clutch = False

        if not has_post_event_access():
            request_post_event_access()

    def _on_orb_updated(self, items: list[OrbItem]) -> None:
        self._orb_items = items
        if self.orb is not None and self._orb_mode == "action":
            self.orb.set_items(items)
            self.orb.set_tint(self.config.orb_tint)

    def _on_quick_key_updated(self, items: list[OrbItem]) -> None:
        self._quick_key_items = items
        if self.orb is not None and self._orb_mode == "key":
            self.orb.set_items(items)
            self.orb.set_tint(self.config.quick_key_tint)

    def _apply_orb_mode(self, mode: str) -> None:
        self._orb_mode = mode
        if self.orb is None:
            return
        if mode == "key":
            self.orb.set_items(self._quick_key_items)
            self.orb.set_tint(self.config.quick_key_tint)
            self.orb.set_mode_label("Quick Key")
        else:
            self.orb.set_items(self._orb_items)
            self.orb.set_tint(self.config.orb_tint)
            self.orb.set_mode_label("Quick Action")

    def _sync_leds(self) -> None:
        if not self.device.is_connected:
            return
        if self.paused:
            self.device.set_player_leds(0x08)  # LED 4 = paused
        elif self.gyro.is_calibrating:
            self.device.set_player_leds(0x0F)  # All LEDs = calibrating
        else:
            self.device.set_player_leds(0x01)  # LED 1 = live

    def _handle_app_action(self, act: InputAction) -> bool:
        """Handle internal app actions; return True if consumed."""
        if act.action == ActionType.TOGGLE_PAUSE:
            self.paused = not self.paused
            self.macos.release_if_pressed()
            self.gyro.reset_smoothing()
            self._sync_leds()
            if self.config.rumble_enabled:
                self.device.pulse_rumble(0.04, self.config.rumble_strength)
            self._last_action_label = "Paused" if self.paused else "Live"
            return True

        if act.action == ActionType.RECALIBRATE_GYRO:
            self.gyro.start_calibration()
            self._sync_leds()
            if self.config.rumble_enabled:
                self.device.pulse_rumble(0.04, self.config.rumble_strength)
            self._last_action_label = "Recalibrating…"
            return True

        if act.action == ActionType.TOGGLE_GYRO:
            self.config.gyro_enabled = not self.config.gyro_enabled
            self.gyro.reset_smoothing()
            save_settings(self.config, self.mapper.profile, self._orb_items, self._quick_key_items)
            if self.settings_win is not None:
                self.settings_win._sync_controls()
            if self.config.rumble_enabled:
                self.device.pulse_rumble(0.03, self.config.rumble_strength)
            self._last_action_label = "Gyro On" if self.config.gyro_enabled else "Gyro Off"
            return True

        if act.action == ActionType.OPEN_SETTINGS:
            if self.settings_win is not None:
                self.settings_win.show()
            self._last_action_label = "Settings"
            return True

        if act.action in (ActionType.QUICK_ORB_TOGGLE, ActionType.QUICK_KEY_ORB_TOGGLE):
            target_mode = "key" if act.action == ActionType.QUICK_KEY_ORB_TOGGLE else "action"
            if self.orb is not None:
                if self.orb.is_open and self._orb_mode == target_mode:
                    self.orb.hide()
                else:
                    self.macos.release_if_pressed()
                    self.gyro.reset_smoothing()
                    self._apply_orb_mode(target_mode)
                    self._orb_prev_buttons = frozenset({Button.L3, Button.PLUS})
                    self._orb_cycle_zone = None
                    self.orb.show()
                if self.config.rumble_enabled:
                    self.device.pulse_rumble(0.032, self.config.rumble_strength)
            self._last_action_label = "Quick Key Orb" if target_mode == "key" else "Quick Orb"
            return True

        return False

    def _process_menu_commands(self) -> None:
        while self.command_queue:
            cmd = self.command_queue.pop(0)
            if cmd == "quit":
                self._should_quit = True
            elif cmd == "toggle_pause":
                self._handle_app_action(InputAction(ActionType.TOGGLE_PAUSE))
            elif cmd == "recalibrate":
                self._handle_app_action(InputAction(ActionType.RECALIBRATE_GYRO))
            elif cmd == "dictation":
                self.macos.execute_actions([InputAction(ActionType.TOGGLE_DICTATION, label="Dictation")])
                self._last_action_label = "Dictation"
            elif cmd == "sens_up":
                self.config.sensitivity = min(40.0, self.config.sensitivity + 2.0)
                save_settings(self.config, self.mapper.profile)
            elif cmd == "sens_down":
                self.config.sensitivity = max(4.0, self.config.sensitivity - 2.0)
                save_settings(self.config, self.mapper.profile)
            elif cmd == "flip_x":
                self.config.flip_x = not self.config.flip_x
                save_settings(self.config, self.mapper.profile)
            elif cmd == "flip_y":
                self.config.flip_y = not self.config.flip_y
                save_settings(self.config, self.mapper.profile)
            elif cmd == "toggle_rumble":
                self.config.rumble_enabled = not self.config.rumble_enabled
                save_settings(self.config, self.mapper.profile, self._orb_items, self._quick_key_items)
            elif cmd == "toggle_gyro":
                self.config.gyro_enabled = not self.config.gyro_enabled
                self.gyro.reset_smoothing()
                save_settings(self.config, self.mapper.profile, self._orb_items, self._quick_key_items)
            elif cmd == "open_settings":
                if self.settings_win is not None:
                    self.settings_win.show()
            elif cmd == "preview_orb":
                if self.orb is not None:
                    if self.orb.is_open and self._orb_mode == "action":
                        self.orb.hide()
                    else:
                        self._apply_orb_mode("action")
                        self.orb.show()
            elif cmd == "preview_quick_key_orb":
                if self.orb is not None:
                    if self.orb.is_open and self._orb_mode == "key":
                        self.orb.hide()
                    else:
                        self._apply_orb_mode("key")
                        self.orb.show()
            elif cmd == "request_access":
                request_post_event_access()

    def _process_orb_packet(self, pkt: ControllerPacket) -> None:
        if self.orb is None or not self.orb.is_open:
            return
        just_pressed = pkt.buttons - self._orb_prev_buttons
        self._orb_prev_buttons = pkt.buttons

        if Button.L3 in just_pressed or Button.B in just_pressed:
            self.orb.hide()
            self.mapper.sync_buttons(pkt.buttons)
            self.gyro.reset_smoothing()
            return

        if Button.A in just_pressed:
            item = self.orb.selected_item()
            self.orb.hide()
            self.mapper.sync_buttons(pkt.buttons)
            self.gyro.reset_smoothing()
            if item is not None:
                if self.config.rumble_enabled:
                    self.device.pulse_rumble(0.036, self.config.rumble_strength)
                self._last_action_label = item.label
                self.macos.execute_actions([item.action])
            return

        # Left Stick Left/Right flick switches between Orbs (Quick Action <-> Quick Key)
        lx, _ly = pkt.left_stick
        if lx >= 0.65:
            if self._orb_cycle_zone != "right":
                self._orb_cycle_zone = "right"
                self._apply_orb_mode("key" if self._orb_mode == "action" else "action")
                if self.config.rumble_enabled:
                    self.device.pulse_rumble(0.024, self.config.rumble_strength)
        elif lx <= -0.65:
            if self._orb_cycle_zone != "left":
                self._orb_cycle_zone = "left"
                self._apply_orb_mode("key" if self._orb_mode == "action" else "action")
                if self.config.rumble_enabled:
                    self.device.pulse_rumble(0.024, self.config.rumble_strength)
        elif abs(lx) < 0.30:
            self._orb_cycle_zone = None

        # Right Stick highlights slice inside current Orb
        rx, ry = pkt.right_stick
        self.orb.update_selection(rx, ry)

    def tick(self) -> bool:
        """Run one poll/process/dispatch cycle. Returns False when app should exit."""
        now = time.monotonic()
        dt = now - self._last_tick
        self._last_tick = now

        self._process_menu_commands()
        if self._should_quit:
            return False

        if not self.device.is_connected:
            if now - self._last_reconnect_try >= 1.5:
                self._last_reconnect_try = now
                if self.device.open():
                    self.gyro.start_calibration()
                    self.mapper.reset()
                    self._sync_leds()
                    self._last_action_label = "Connected"
        else:
            packets = self.device.read_packets()
            was_calibrating = self.gyro.is_calibrating
            for pkt in packets:
                self._battery = pkt.battery_level
                if self.settings_win is not None and self.settings_win.is_capturing_gamepad:
                    self.settings_win.feed_controller_packet(pkt.buttons)
                    continue
                if self.orb is not None and self.orb.is_open:
                    self._process_orb_packet(pkt)
                    continue
                actions = self.mapper.process(pkt, paused=self.paused)
                dispatch: list[InputAction] = []
                rumble_triggered = False
                for act in actions:
                    if not self._handle_app_action(act):
                        if act.label:
                            self._last_action_label = act.label
                        if act.action not in (
                            ActionType.MOVE_DELTA,
                            ActionType.SCROLL,
                            ActionType.LEFT_UP,
                        ):
                            rumble_triggered = True
                        dispatch.append(act)

                if rumble_triggered and self.config.rumble_enabled:
                    self.device.pulse_rumble(0.030, self.config.rumble_strength)

                if not self.paused and self.config.gyro_enabled:
                    clutch_held = self.mapper.is_gyro_suppressed(pkt.timestamp)
                    precision_held = self.mapper.is_precision_held()
                    move_act = self.gyro.process(
                        pkt.imu_samples,
                        dt=dt / max(1, len(packets)),
                        clutch_held=clutch_held,
                        precision_held=precision_held,
                    )
                    if move_act is not None:
                        dispatch.append(move_act)

                if self.debug:
                    clutch_now = self.mapper.is_gyro_suppressed(pkt.timestamp)
                    if pkt.buttons != self._dbg_last_buttons or clutch_now != self._dbg_last_clutch:
                        self._dbg_last_buttons = pkt.buttons
                        self._dbg_last_clutch = clutch_now
                        b3, b4, b5 = pkt.raw_button_bytes
                        btns_str = ",".join(sorted(b.name for b in pkt.buttons)) or "NONE"
                        acts_str = ",".join(a.action.name for a in dispatch) or "NONE"
                        print(
                            f"[DBG] raw=[{b3:#04x},{b4:#04x},{b5:#04x}] btns=[{btns_str}] "
                            f"clutch={clutch_now} actions=[{acts_str}]",
                            flush=True,
                        )

                if dispatch:
                    self.macos.execute_actions(dispatch)

            if was_calibrating and not self.gyro.is_calibrating:
                self._sync_leds()
                self._last_action_label = "Ready"

        if self.menubar is not None and (now - self._last_ui_refresh >= 0.2):
            self._last_ui_refresh = now
            self.menubar.update(
                MenuBarState(
                    connected=self.device.is_connected,
                    paused=self.paused,
                    calibrating=self.gyro.is_calibrating,
                    accessibility_trusted=has_post_event_access(),
                    sensitivity=self.config.sensitivity,
                    gyro_enabled=self.config.gyro_enabled,
                    flip_x=self.config.flip_x,
                    flip_y=self.config.flip_y,
                    rumble_enabled=self.config.rumble_enabled,
                    battery_level=self._battery,
                    last_action=self._last_action_label,
                )
            )
        if self.settings_win is not None and (now - self._last_ui_refresh < 0.05):
            self.settings_win.update_live_status(
                connected=self.device.is_connected,
                paused=self.paused,
                battery=self._battery,
            )

        return True

    def shutdown(self) -> None:
        """Release any held mouse drag and close the HID connection."""
        self.macos.release_if_pressed()
        self.device.close()


class _TickDelegate(Foundation.NSObject):
    def initWithRuntime_(self, runtime: JoystickControlRuntime):
        self = objc.super(_TickDelegate, self).init()
        if self is None:
            return None
        self.runtime = runtime
        return self

    def onTick_(self, timer) -> None:
        if not self.runtime.tick():
            timer.invalidate()
            AppKit.NSApplication.sharedApplication().terminate_(None)


def _run_sniff(duration_s: float = 8.0) -> None:
    """Wait for controller, capture baseline, and print changing HID bytes (draining buffer)."""
    dev = ProControllerDevice()
    print("Waiting for Controller…", flush=True)
    while not dev.open():
        time.sleep(0.5)
    print("Connected! Keep controller still for 1s baseline…", flush=True)
    time.sleep(0.4)
    base: list[int] | None = None
    t0 = time.monotonic()
    while time.monotonic() - t0 < 1.0:
        while dev._dev is not None:
            raw = dev._dev.read(64)
            if not raw:
                break
            if raw[0] == 0x30:
                base = list(raw)
        time.sleep(0.01)
    print("Baseline captured. Press and HOLD ZL (and try L, ZR, R) for 8s…", flush=True)
    t1 = time.monotonic()
    last_btn_bytes: tuple[int, int, int] | None = None
    while time.monotonic() - t1 < duration_s:
        latest: list[int] | None = None
        while dev._dev is not None:
            raw = dev._dev.read(64)
            if not raw:
                break
            latest = list(raw)
        if latest and base:
            btn_bytes = (latest[3], latest[4], latest[5])
            if btn_bytes != last_btn_bytes:
                last_btn_bytes = btn_bytes
                print(
                    f"hdr={hex(latest[0])} btns(3..5)=[{hex(latest[3])}, {hex(latest[4])}, {hex(latest[5])}]",
                    flush=True,
                )
            other_diffs = {
                i: (hex(base[i]), hex(latest[i]))
                for i in (0, 2, 12, *range(49, len(latest)))
                if i < len(latest) and latest[i] != base[i]
            }
            if other_diffs:
                print(f"other_diffs={other_diffs}", flush=True)
        time.sleep(0.02)
    dev.close()


def main() -> None:
    """CLI entrypoint for the Menu Bar app, headless daemon, and HID sniffer."""
    parser = argparse.ArgumentParser(description="Operate macOS with a generic game controller")
    parser.add_argument("--headless", action="store_true", help="Run without macOS Menu Bar icon")
    parser.add_argument("--sensitivity", type=float, default=None, help="Gyro cursor sensitivity")
    parser.add_argument("--flip-x", action="store_true", help="Invert horizontal gyro axis")
    parser.add_argument("--no-flip-y", action="store_true", help="Disable default vertical gyro inversion")
    parser.add_argument("--no-rumble", action="store_true", help="Disable tactile rumble feedback")
    parser.add_argument("--settings", action="store_true", help="Open native Settings window on launch")
    parser.add_argument("--debug", action="store_true", help="Print live button & clutch debug logs")
    parser.add_argument("--sniff", action="store_true", help="Sniff raw HID byte diffs for buttons")
    args = parser.parse_args()

    if args.sniff:
        _run_sniff()
        return

    config, profile, orb_items, quick_key_items = load_settings()
    if args.sensitivity is not None:
        config.sensitivity = args.sensitivity
    if args.flip_x:
        config.flip_x = True
    if args.no_flip_y:
        config.flip_y = False
    if args.no_rumble:
        config.rumble_enabled = False

    if args.headless:
        runtime = JoystickControlRuntime(
            config=config,
            profile=profile,
            orb_items=orb_items,
            quick_key_items=quick_key_items,
            headless=True,
            debug=args.debug,
        )
        stop = False

        def _on_sig(signum, frame):
            nonlocal stop
            stop = True

        signal.signal(signal.SIGINT, _on_sig)
        signal.signal(signal.SIGTERM, _on_sig)
        try:
            while not stop and runtime.tick():
                time.sleep(1.0 / 120.0)
        finally:
            runtime.shutdown()
        return

    app = AppKit.NSApplication.sharedApplication()
    app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)

    runtime = JoystickControlRuntime(
        config=config,
        profile=profile,
        orb_items=orb_items,
        quick_key_items=quick_key_items,
        headless=False,
        debug=args.debug,
    )
    if args.settings and runtime.settings_win is not None:
        runtime.settings_win.show()
    delegate = _TickDelegate.alloc().initWithRuntime_(runtime)
    timer = Foundation.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        1.0 / 120.0, delegate, "onTick:", None, True
    )
    Foundation.NSRunLoop.currentRunLoop().addTimer_forMode_(timer, Foundation.NSRunLoopCommonModes)

    signal.signal(signal.SIGINT, lambda *_: runtime.command_queue.append("quit"))
    try:
        app.run()
    finally:
        runtime.shutdown()


if __name__ == "__main__":
    main()
