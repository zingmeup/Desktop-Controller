"""Controller status, calibration, axis inversion, and rumble feedback panel."""

from __future__ import annotations

from collections.abc import Callable

import AppKit
import Foundation
import objc

from desktop_controller.macos_input import has_post_event_access
from desktop_controller.panels.ui_helpers import (
    add_divider,
    format_dictation_hotkey,
    group_title,
    make_card,
    section_header,
)
from desktop_controller.types import AppConfig


class _ControllerTarget(Foundation.NSObject):
    def initWithOwner_(self, owner: ControllerPanel):
        self = objc.super(_ControllerTarget, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    @objc.IBAction
    def onCommand_(self, sender) -> None:
        cmd = str(sender.representedObject() or "")
        if cmd:
            self.owner.emit_command(cmd)

    @objc.IBAction
    def onCheckboxChanged_(self, sender) -> None:
        self.owner.handle_checkbox(sender)

    @objc.IBAction
    def onSliderChanged_(self, sender) -> None:
        self.owner.handle_slider(sender)


class ControllerPanel:
    """Builds and manages the Controller sidebar section."""

    def __init__(
        self,
        config: AppConfig,
        on_save: Callable[[], None],
        on_command: Callable[[str], None],
    ) -> None:
        self.config = config
        self._on_save = on_save
        self.emit_command = on_command
        self._target = _ControllerTarget.alloc().initWithOwner_(self)

        self._status_lbl: AppKit.NSTextField | None = None
        self._battery_lbl: AppKit.NSTextField | None = None
        self._access_lbl: AppKit.NSTextField | None = None
        self._access_btn: AppKit.NSButton | None = None
        self._pause_btn: AppKit.NSButton | None = None
        self._checkboxes: dict[str, AppKit.NSButton] = {}
        self._rumble_slider: tuple[AppKit.NSSlider, AppKit.NSTextField, str] | None = None

    def build(self, w: float, h: float) -> AppKit.NSView:
        """Build the Controller panel NSView."""
        view = AppKit.NSView.alloc().initWithFrame_(AppKit.NSMakeRect(0.0, 0.0, w, h))
        section_header(view, "Controller", h - 58.0, w)
        card_w = w - 56.0

        c1_h = 160.0
        c1 = make_card(view, 28.0, h - 72.0 - c1_h, card_w, c1_h)
        info_rows = [
            ("Status", "Searching…", "_status_lbl"),
            ("Battery", "—", "_battery_lbl"),
            ("Accessibility", "Granted" if has_post_event_access() else "Not Granted", "_access_lbl"),
            ("Dictation Shortcut", format_dictation_hotkey(), None),
        ]
        ry = c1_h - 32.0
        for idx, (title, initial, attr) in enumerate(info_rows):
            k_lbl = AppKit.NSTextField.labelWithString_(title)
            k_lbl.setFont_(AppKit.NSFont.systemFontOfSize_(13.0))
            k_lbl.setFrame_(AppKit.NSMakeRect(16.0, ry, 150.0, 20.0))
            c1.addSubview_(k_lbl)

            v_lbl = AppKit.NSTextField.labelWithString_(initial)
            v_lbl.setFont_(AppKit.NSFont.systemFontOfSize_(13.0))
            v_lbl.setTextColor_(AppKit.NSColor.secondaryLabelColor())
            v_lbl.setAlignment_(AppKit.NSTextAlignmentRight)
            v_lbl.setFrame_(AppKit.NSMakeRect(180.0, ry, card_w - 196.0, 20.0))
            c1.addSubview_(v_lbl)
            if attr:
                setattr(self, attr, v_lbl)
            if idx < len(info_rows) - 1:
                add_divider(c1, ry - 9.0, card_w)
            ry -= 38.0

        btn_y = h - 72.0 - c1_h - 40.0
        pause_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Pause Controller", self._target, "onCommand:"
        )
        pause_btn.setRepresentedObject_("toggle_pause")
        pause_btn.setAccessibilityLabel_("Pause or resume controller")
        pause_btn.setFrame_(AppKit.NSMakeRect(w - 28.0 - 144.0, btn_y, 144.0, 28.0))
        view.addSubview_(pause_btn)
        self._pause_btn = pause_btn

        cal_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Recalibrate Gyro", self._target, "onCommand:"
        )
        cal_btn.setRepresentedObject_("recalibrate")
        cal_btn.setAccessibilityLabel_("Recalibrate gyroscope zero-point")
        cal_btn.setFrame_(AppKit.NSMakeRect(w - 28.0 - 144.0 - 152.0, btn_y, 144.0, 28.0))
        view.addSubview_(cal_btn)

        acc_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Grant Access…", self._target, "onCommand:"
        )
        acc_btn.setRepresentedObject_("request_access")
        acc_btn.setAccessibilityLabel_("Grant macOS Accessibility permission")
        acc_btn.setFrame_(AppKit.NSMakeRect(28.0, btn_y, 130.0, 28.0))
        acc_btn.setHidden_(has_post_event_access())
        view.addSubview_(acc_btn)
        self._access_btn = acc_btn

        inv_title_y = btn_y - 34.0
        group_title(view, "Axis Inversion", inv_title_y, w)
        c2_h = 118.0
        c2 = make_card(view, 28.0, inv_title_y - 8.0 - c2_h, card_w, c2_h)
        inv_groups = [
            ("Gyroscope", "flip_x", "flip_y"),
            ("Right Stick", "stick_pointer_flip_x", "stick_pointer_flip_y"),
            ("Left Stick", "scroll_flip_x", "scroll_flip_y"),
        ]
        iy = c2_h - 30.0
        for idx, (label, fx_attr, fy_attr) in enumerate(inv_groups):
            lbl = AppKit.NSTextField.labelWithString_(label)
            lbl.setFont_(AppKit.NSFont.systemFontOfSize_(13.0))
            lbl.setFrame_(AppKit.NSMakeRect(16.0, iy, 140.0, 20.0))
            c2.addSubview_(lbl)

            cx = AppKit.NSButton.checkboxWithTitle_target_action_(
                "Flip X", self._target, "onCheckboxChanged:"
            )
            cx.setAccessibilityLabel_(f"{label} flip X axis")
            cx.setFrame_(AppKit.NSMakeRect(card_w - 190.0, iy, 82.0, 20.0))
            c2.addSubview_(cx)
            self._checkboxes[fx_attr] = cx

            cy = AppKit.NSButton.checkboxWithTitle_target_action_(
                "Flip Y", self._target, "onCheckboxChanged:"
            )
            cy.setAccessibilityLabel_(f"{label} flip Y axis")
            cy.setFrame_(AppKit.NSMakeRect(card_w - 98.0, iy, 82.0, 20.0))
            c2.addSubview_(cy)
            self._checkboxes[fy_attr] = cy

            if idx < len(inv_groups) - 1:
                add_divider(c2, iy - 9.0, card_w)
            iy -= 38.0

        fb_title_y = inv_title_y - 8.0 - c2_h - 24.0
        group_title(view, "Feedback", fb_title_y, w)
        c3_h = 80.0
        c3 = make_card(view, 28.0, fb_title_y - 8.0 - c3_h, card_w, c3_h)
        rumble = AppKit.NSButton.checkboxWithTitle_target_action_(
            "Tactile Rumble Feedback", self._target, "onCheckboxChanged:"
        )
        rumble.setAccessibilityLabel_("Tactile rumble feedback")
        rumble.setFrame_(AppKit.NSMakeRect(16.0, c3_h - 30.0, 260.0, 22.0))
        c3.addSubview_(rumble)
        self._checkboxes["rumble_enabled"] = rumble

        add_divider(c3, c3_h - 39.0, card_w)

        r_lbl = AppKit.NSTextField.labelWithString_("Rumble Strength")
        r_lbl.setFont_(AppKit.NSFont.systemFontOfSize_(13.0))
        r_lbl.setFrame_(AppKit.NSMakeRect(16.0, 11.0, 150.0, 20.0))
        c3.addSubview_(r_lbl)

        r_slider = AppKit.NSSlider.sliderWithValue_minValue_maxValue_target_action_(
            float(self.config.rumble_strength), 0.10, 1.00, self._target, "onSliderChanged:"
        )
        r_slider.setAccessibilityLabel_("Rumble strength")
        r_slider.setFrame_(AppKit.NSMakeRect(180.0, 10.0, card_w - 265.0, 22.0))
        c3.addSubview_(r_slider)

        r_val = AppKit.NSTextField.labelWithString_(f"{self.config.rumble_strength:.0%}")
        r_val.setFont_(
            AppKit.NSFont.monospacedDigitSystemFontOfSize_weight_(12.5, AppKit.NSFontWeightMedium)
        )
        r_val.setTextColor_(AppKit.NSColor.secondaryLabelColor())
        r_val.setAlignment_(AppKit.NSTextAlignmentRight)
        r_val.setFrame_(AppKit.NSMakeRect(card_w - 78.0, 11.0, 62.0, 20.0))
        c3.addSubview_(r_val)
        self._rumble_slider = (r_slider, r_val, "{:.0%}")
        self.sync_controls()
        return view

    def sync_controls(self) -> None:
        """Sync UI controls from self.config."""
        for attr, chk in self._checkboxes.items():
            chk.setState_(
                AppKit.NSControlStateValueOn if getattr(self.config, attr) else AppKit.NSControlStateValueOff
            )
        if self._rumble_slider is not None:
            slider, val_lbl, fmt = self._rumble_slider
            val = float(self.config.rumble_strength)
            slider.setDoubleValue_(val)
            val_lbl.setStringValue_(fmt.format(val))

    def update_live_status(self, connected: bool, paused: bool, battery: int) -> None:
        """Update live connection, battery, pause, and accessibility labels."""
        if self._status_lbl is not None:
            conn_txt = "Connected (Bluetooth)" if connected else "Searching for Controller…"
            self._status_lbl.setStringValue_(conn_txt)
        if self._battery_lbl is not None:
            self._battery_lbl.setStringValue_(f"{battery} / 8" if connected else "—")
        if self._pause_btn is not None:
            self._pause_btn.setTitle_("Resume Controller" if paused else "Pause Controller")
        granted = has_post_event_access()
        if self._access_lbl is not None:
            self._access_lbl.setStringValue_("Granted" if granted else "Not Granted")
            self._access_lbl.setTextColor_(
                AppKit.NSColor.systemGreenColor()
                if granted
                else AppKit.NSColor.systemOrangeColor()
            )
        if self._access_btn is not None:
            self._access_btn.setHidden_(granted)

    def handle_checkbox(self, sender) -> None:
        for attr, chk in self._checkboxes.items():
            if chk == sender:
                setattr(self.config, attr, chk.state() == AppKit.NSControlStateValueOn)
                self._on_save()
                return

    def handle_slider(self, sender) -> None:
        if self._rumble_slider is None:
            return
        slider, val_lbl, fmt = self._rumble_slider
        if slider == sender:
            val = float(slider.doubleValue())
            self.config.rumble_strength = val
            val_lbl.setStringValue_(fmt.format(val))
            self._on_save()
