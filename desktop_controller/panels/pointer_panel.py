"""Pointer, stick, scroll, and precision feel settings panel."""

from __future__ import annotations

from collections.abc import Callable

import AppKit
import Foundation
import objc

from desktop_controller.panels.ui_helpers import (
    add_divider,
    group_title,
    make_card,
    section_header,
)
from desktop_controller.types import AppConfig


class _PointerTarget(Foundation.NSObject):
    def initWithOwner_(self, owner: PointerPanel):
        self = objc.super(_PointerTarget, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    @objc.IBAction
    def onSliderChanged_(self, sender) -> None:
        self.owner.handle_slider(sender)

    @objc.IBAction
    def onCheckboxChanged_(self, sender) -> None:
        self.owner.handle_checkbox(sender)

    @objc.IBAction
    def onResetPointer_(self, _sender) -> None:
        self.owner.reset_defaults()


class PointerPanel:
    """Builds and manages the Pointer & Feel sidebar section."""

    def __init__(self, config: AppConfig, on_save: Callable[[], None]) -> None:
        self.config = config
        self._on_save = on_save
        self._target = _PointerTarget.alloc().initWithOwner_(self)
        self._sliders: dict[str, tuple[AppKit.NSSlider, AppKit.NSTextField, str]] = {}
        self._gyro_chk: AppKit.NSButton | None = None

    def build(self, w: float, h: float) -> AppKit.NSView:
        """Build the Pointer & Feel panel NSView."""
        view = AppKit.NSView.alloc().initWithFrame_(AppKit.NSMakeRect(0.0, 0.0, w, h))
        section_header(view, "Pointer & Feel", h - 58.0, w)
        gyro_chk = AppKit.NSButton.checkboxWithTitle_target_action_(
            "Enable Gyroscope Pointing", self._target, "onCheckboxChanged:"
        )
        gyro_chk.setAccessibilityLabel_("Enable gyroscope pointing")
        gyro_chk.setFrame_(AppKit.NSMakeRect(w - 28.0 - 205.0, h - 56.0, 205.0, 22.0))
        view.addSubview_(gyro_chk)
        self._gyro_chk = gyro_chk

        card_w = w - 56.0
        mono_font = AppKit.NSFont.monospacedDigitSystemFontOfSize_weight_(
            12.5, AppKit.NSFontWeightMedium
        )

        groups = [
            (
                "Gyroscope",
                [
                    ("sensitivity", "Gyro Sensitivity", 4.0, 40.0, "{:.0f}"),
                    ("smoothing_alpha", "Gyro Smoothing", 0.10, 1.00, "{:.2f}"),
                    ("deadzone_dps", "Gyro Deadzone (deg/s)", 0.0, 4.0, "{:.1f}"),
                    ("accel_gain", "Gyro Acceleration", 0.0, 0.06, "{:.3f}"),
                ],
            ),
            (
                "Right Stick",
                [
                    ("stick_pointer_speed", "Right Stick Speed", 4.0, 30.0, "{:.0f}"),
                    ("stick_pointer_deadzone", "Right Stick Deadzone", 0.05, 0.35, "{:.2f}"),
                ],
            ),
            (
                "Left Stick",
                [
                    ("scroll_speed", "Scroll Speed (Left Stick)", 8.0, 50.0, "{:.0f}"),
                    ("scroll_deadzone", "Left Stick Deadzone", 0.05, 0.35, "{:.2f}"),
                    ("text_nav_speed", "Text Nav Speed (ZL + Stick)", 0.10, 1.00, "{:.0%}"),
                ],
            ),
            (
                "Precision & Click",
                [
                    ("precision_scale", "Precision Scale", 0.15, 0.75, "{:.2f}×"),
                    ("drag_hold_s", "Drag Hold Time", 0.10, 0.50, "{:.2f}s"),
                ],
            ),
        ]

        y = h - 88.0
        for g_title, specs in groups:
            group_title(view, g_title, y, w)
            y -= 5.0
            card_h = len(specs) * 30.0 + 6.0
            card = make_card(view, 28.0, y - card_h, card_w, card_h)
            ry = card_h - 25.0
            for idx, (attr, title, min_v, max_v, fmt) in enumerate(specs):
                lbl = AppKit.NSTextField.labelWithString_(title)
                lbl.setFont_(AppKit.NSFont.systemFontOfSize_(13.0))
                lbl.setFrame_(AppKit.NSMakeRect(16.0, ry, 185.0, 20.0))
                card.addSubview_(lbl)

                slider = AppKit.NSSlider.sliderWithValue_minValue_maxValue_target_action_(
                    float(getattr(self.config, attr)), min_v, max_v, self._target, "onSliderChanged:"
                )
                slider.setAccessibilityLabel_(title)
                slider.setFrame_(AppKit.NSMakeRect(206.0, ry - 1.0, card_w - 295.0, 22.0))
                card.addSubview_(slider)

                val_lbl = AppKit.NSTextField.labelWithString_(fmt.format(getattr(self.config, attr)))
                val_lbl.setFont_(mono_font)
                val_lbl.setTextColor_(AppKit.NSColor.secondaryLabelColor())
                val_lbl.setAlignment_(AppKit.NSTextAlignmentRight)
                val_lbl.setFrame_(AppKit.NSMakeRect(card_w - 82.0, ry, 66.0, 20.0))
                card.addSubview_(val_lbl)

                self._sliders[attr] = (slider, val_lbl, fmt)
                if idx < len(specs) - 1:
                    add_divider(card, ry - 7.0, card_w)
                ry -= 30.0

            y -= card_h + 26.0

        reset_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Reset Pointer Defaults", self._target, "onResetPointer:"
        )
        reset_btn.setFrame_(AppKit.NSMakeRect(w - 28.0 - 175.0, 14.0, 175.0, 28.0))
        view.addSubview_(reset_btn)
        self.sync_controls()
        return view

    def sync_controls(self) -> None:
        """Sync slider and checkbox values from self.config."""
        for attr, (slider, val_lbl, fmt) in self._sliders.items():
            val = float(getattr(self.config, attr))
            slider.setDoubleValue_(val)
            val_lbl.setStringValue_(fmt.format(val))
        if self._gyro_chk is not None:
            self._gyro_chk.setState_(
                AppKit.NSControlStateValueOn if self.config.gyro_enabled else AppKit.NSControlStateValueOff
            )

    def handle_slider(self, sender) -> None:
        for attr, (slider, val_lbl, fmt) in self._sliders.items():
            if slider == sender:
                val = float(slider.doubleValue())
                setattr(self.config, attr, val)
                val_lbl.setStringValue_(fmt.format(val))
                self._on_save()
                return

    def handle_checkbox(self, sender) -> None:
        if self._gyro_chk is not None and sender == self._gyro_chk:
            self.config.gyro_enabled = self._gyro_chk.state() == AppKit.NSControlStateValueOn
            self._on_save()

    def reset_defaults(self) -> None:
        """Restore all Pointer & Feel slider settings to AppConfig defaults."""
        defaults = AppConfig()
        for attr in self._sliders:
            setattr(self.config, attr, getattr(defaults, attr))
        self.sync_controls()
        self._on_save()
