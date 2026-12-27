"""Mocked UI & Liquid Glass Orb scenario tests."""

from __future__ import annotations

from pathlib import Path

import AppKit
import pytest

from desktop_controller.bindings import (
    ButtonTrigger,
    Layer,
    apply_dpad_preset,
    default_mapping_profile,
    default_orb_items,
    default_quick_key_items,
    detect_dpad_preset,
)
from desktop_controller.orb import LiquidGlassOrb
from desktop_controller.settings_window import SettingsWindow
from desktop_controller.types import ActionType, AppConfig, Button, InputAction, StickMode


def _ensure_nsapp() -> None:
    app = AppKit.NSApplication.sharedApplication()
    app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)


def test_settings_window_all_sections_and_actions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ensure_nsapp()
    from desktop_controller.config_store import list_profiles, save_settings

    monkeypatch.setattr(
        "desktop_controller.settings_window.save_settings",
        lambda *a, **kw: save_settings(*a, path=tmp_path / "config.json", **kw),
    )
    monkeypatch.setattr(
        "desktop_controller.settings_window.list_profiles",
        lambda: list_profiles(path=tmp_path / "config.json"),
    )
    switched_profiles: list[str] = []
    cfg = AppConfig()
    prof = default_mapping_profile()
    orb_items = default_orb_items()
    qk_items = default_quick_key_items()

    sw = SettingsWindow(
        cfg,
        prof,
        orb_items=orb_items,
        quick_key_items=qk_items,
        on_profile_changed=lambda new_p: switched_profiles.append(new_p.profile_id),
    )
    sw.update_live_status(connected=True, paused=False, battery=7)
    sw.update_live_status(connected=True, paused=True, battery=4)
    sw.update_live_status(connected=False, paused=False, battery=0)

    # Cycle all 4 sidebar sections
    for idx in range(4):
        sw.select_section(idx)

    # Button Mapping: single unified list, StickMode.ZONES on ZL, conflict, reset
    sw.select_section(1)
    assert sw._mapping_doc is not None
    prof.bind_stick_mode("left", Layer.ZL, StickMode.ZONES)
    prof.bind_button(Button.A, InputAction(ActionType.CLOSE_TAB, label="Close Tab"), layer=Layer.ZL)
    sw._rebuild_mapping_rows()
    assert any(
        hasattr(k, "stick") and k.stick == "left" and k.layer == Layer.ZL
        for k, _, _ in sw._mapping_rows
    )
    sw._reset_mapping_layer()
    assert prof.stick_modes[("left", Layer.ZL)] == StickMode.NONE

    # Pointer & Feel: reset defaults
    cfg.accel_gain = 0.05
    cfg.drag_hold_s = 0.40
    sw._reset_pointer_defaults()
    assert cfg.accel_gain == AppConfig().accel_gain
    assert cfg.drag_hold_s == AppConfig().drag_hold_s

    # Quick Action & Quick Key: add, select, remove, switch mode, reset
    sw.select_section(3)
    start_len = len(sw.orb_items)
    sw._add_orb_row()
    assert len(sw.orb_items) == start_len + 1
    sw._select_orb_row(len(sw.orb_items) - 1)
    sw._remove_selected_orb_row()
    assert len(sw.orb_items) == start_len

    assert sw._orb_mode_seg is not None
    sw._orb_mode_seg.setSelectedSegment_(1)
    sw._handle_orb_mode_changed()
    assert sw._is_quick_key_mode() is True
    sw._reset_orb_defaults()

    # Quick Action uses unified categorized submenu popup
    _, _, orb_popup0, _ = sw._orb_rows[0]
    play_item = sw._find_menu_item_for_action(orb_popup0.menu(), ActionType.PLAY_PAUSE.name)
    assert play_item is not None
    sw._handle_orb_popup(play_item)
    assert sw.quick_key_items[0].action.action == ActionType.PLAY_PAUSE
    sw._reset_orb_defaults()

    # Switch profile to Modifier-First
    sw.select_section(1)
    assert sw._profile_popup is not None
    monkeypatch.setattr(
        "desktop_controller.settings_window.load_profile",
        lambda pid: __import__("desktop_controller.config_store", fromlist=["load_profile"]).load_profile(
            pid, path=tmp_path / "config.json"
        ),
    )
    sw._profile_popup.selectItemAtIndex_(1)
    sw._handle_profile_changed(sw._profile_popup)
    assert sw.profile.profile_id == "modifier_first"
    assert switched_profiles == ["modifier_first"]
    assert Layer.ZL_L in sw._dpad_preset_popups

    # Interactive ControllerMapPopover: feed live combo and commit
    sw._controller_map_popover.show_relative_to(
        sw._profile_popup,
        lambda c: sw.profile.chords.setdefault(
            c, InputAction(ActionType.MUTE_AUDIO, label="Mute")
        ),
    )
    assert sw.is_capturing_gamepad is True
    sw.feed_controller_packet(frozenset({Button.X, Button.Y}))
    sw._controller_map_popover._commit()
    assert frozenset({Button.X, Button.Y}) in sw.profile.chords
    sw._rebuild_mapping_rows()
    assert len(sw._custom_removable_keys) >= 1

    # Categorized submenu popup: select an action from a submenu and apply via handler
    key0, popup0, _ = sw._mapping_rows[0]
    vol_item = sw._find_menu_item_for_action(popup0.menu(), ActionType.VOLUME_UP.name)
    assert vol_item is not None
    sw._handle_mapping_popup(vol_item)
    assert sw.profile.button_press[key0].action == ActionType.VOLUME_UP

    # D-Pad 4-way preset detection & application
    def_prof = default_mapping_profile()
    assert detect_dpad_preset(def_prof, Layer.BASE) == "Arrow Keys (Text Nav)"
    assert detect_dpad_preset(def_prof, Layer.ZR) == "Spaces & Mission Control"
    assert detect_dpad_preset(def_prof, Layer.ZL) is None
    assert apply_dpad_preset(def_prof, Layer.ZL, "Arrow Keys (Text Nav)") is True
    assert def_prof.button_press[ButtonTrigger(Button.DPAD_UP, Layer.ZL)].action == ActionType.ARROW_UP
    assert def_prof.button_press[ButtonTrigger(Button.DPAD_RIGHT, Layer.ZL)].action == ActionType.ARROW_RIGHT
    assert detect_dpad_preset(def_prof, Layer.ZL) == "Arrow Keys (Text Nav)"


def test_liquid_glass_orb_modes_tints_and_selection() -> None:
    _ensure_nsapp()
    orb_items = default_orb_items()
    qk_items = default_quick_key_items()
    orb = LiquidGlassOrb(orb_items)

    for tint in ("clear", "blue", "indigo", "teal", "rose", "amber", "graphite"):
        orb.set_tint(tint)

    orb.set_mode_label("Quick Action")
    orb.show()
    assert orb.is_open is True
    assert orb.update_selection(0.0, 0.9) == 0
    assert orb.selected_item() is not None
    assert orb.selected_item().label == orb_items[0].label

    orb.set_items(qk_items)
    orb.set_mode_label("Quick Key")
    assert orb.update_selection(0.9, 0.0) == 3
    assert orb.selected_item() is not None
    assert orb.selected_item().label == qk_items[3].label
    orb.hide()
    assert orb.is_open is False
