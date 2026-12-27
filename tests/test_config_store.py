"""Unit tests for JSON persistence of AppConfig, MappingProfile, and Orb items."""

from pathlib import Path

from desktop_controller.bindings import (
    ButtonTrigger,
    Layer,
    OrbItem,
    StickZoneTrigger,
    default_mapping_profile,
    default_orb_items,
    default_quick_key_items,
    modifier_first_mapping_profile,
    open_app,
)
from desktop_controller.config_store import (
    create_custom_profile,
    delete_custom_profile,
    export_configuration,
    import_configuration,
    list_profiles,
    load_profile,
    load_settings,
    save_settings,
)
from desktop_controller.types import ActionType, AppConfig, Button, InputAction, StickMode


def test_save_and_load_settings_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg = AppConfig(
        sensitivity=24.0,
        flip_x=True,
        flip_y=False,
        stick_pointer_flip_y=True,
        scroll_flip_y=True,
        rumble_enabled=False,
    )
    prof = default_mapping_profile()
    prof.bind_shortcut(Button.X, "cmd+shift+4", label="Screenshot", layer=Layer.ZL)
    prof.bind_button(Button.A, InputAction(ActionType.MUTE_AUDIO, label="Mute"), layer=Layer.ZR)
    prof.bind_stick_mode("left", Layer.BASE, StickMode.POINTER)
    prof.bind_stick_zone(
        "right", "up", InputAction(ActionType.TOGGLE_GYRO, label="Gyro"), layer=Layer.ZL
    )
    orb = [OrbItem("Finder", "folder", open_app("Finder", label="Finder"))]

    save_settings(cfg, prof, orb_items=orb, quick_key_items=orb, path=cfg_path)
    loaded_cfg, loaded_prof, loaded_orb, loaded_qk = load_settings(path=cfg_path)

    assert loaded_cfg.sensitivity == 24.0
    assert loaded_cfg.flip_x is True
    assert loaded_cfg.flip_y is False
    assert loaded_cfg.stick_pointer_flip_y is True
    assert loaded_cfg.scroll_flip_y is True
    assert loaded_cfg.rumble_enabled is False

    x_act = loaded_prof.button_press[ButtonTrigger(Button.X, Layer.ZL)]
    assert x_act.action == ActionType.KEY_SHORTCUT
    assert x_act.shortcut is not None
    assert x_act.shortcut.modifiers == ("cmd", "shift")

    a_act = loaded_prof.button_press[ButtonTrigger(Button.A, Layer.ZR)]
    assert a_act.action == ActionType.MUTE_AUDIO

    assert loaded_prof.stick_modes[("left", Layer.BASE)] == StickMode.POINTER
    z_act = loaded_prof.stick_zones[StickZoneTrigger("right", "up", Layer.ZL)]
    assert z_act.action == ActionType.TOGGLE_GYRO

    assert len(loaded_orb) == 1
    assert loaded_orb[0].label == "Finder"
    assert loaded_orb[0].action.action == ActionType.OPEN_APP
    assert loaded_orb[0].action.app_name == "Finder"
    assert len(loaded_qk) == 1
    assert loaded_qk[0].label == "Finder"


def test_per_profile_persistence_and_switching(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg = AppConfig(active_profile="default")
    def_prof = default_mapping_profile()
    def_prof.bind_button(Button.A, InputAction(ActionType.MUTE_AUDIO, label="Mute"), layer=Layer.ZR)
    save_settings(cfg, def_prof, path=cfg_path)

    cfg.active_profile = "modifier_first"
    mod_prof = modifier_first_mapping_profile()
    mod_prof.bind_button(Button.MINUS, InputAction(ActionType.SHOW_DESKTOP, label="Desktop"), layer=Layer.BASE)
    save_settings(cfg, mod_prof, path=cfg_path)

    loaded_cfg, loaded_mod, _, _ = load_settings(path=cfg_path)
    assert loaded_cfg.active_profile == "modifier_first"
    assert loaded_mod.profile_id == "modifier_first"
    assert loaded_mod.button_press[ButtonTrigger(Button.MINUS, Layer.BASE)].action == ActionType.SHOW_DESKTOP

    loaded_def = load_profile("default", path=cfg_path)
    assert loaded_def.button_press[ButtonTrigger(Button.A, Layer.ZR)].action == ActionType.MUTE_AUDIO


def test_custom_profile_crud_and_import_export(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    export_path = tmp_path / "exported_coding.json"

    base_mod = modifier_first_mapping_profile()
    custom = create_custom_profile("Coding Mode", base_mod, path=cfg_path)
    assert custom.profile_id == "coding_mode"
    assert custom.layer_scheme == "zl_l"

    custom.bind_shortcut(Button.A, "cmd+shift+p", label="Command Palette", layer=Layer.ZL)
    cfg = AppConfig(active_profile=custom.profile_id, sensitivity=21.0)
    orb = default_orb_items()
    qk = default_quick_key_items()
    save_settings(cfg, custom, orb_items=orb, quick_key_items=qk, path=cfg_path)

    profiles = list_profiles(path=cfg_path)
    assert ("coding_mode", "Coding Mode", False) in profiles

    export_configuration(cfg, custom, orb, qk, export_path)
    assert export_path.exists()

    # Delete custom profile and verify it's gone (built-in cannot be deleted)
    assert delete_custom_profile("default", path=cfg_path) is False
    assert delete_custom_profile("coding_mode", path=cfg_path) is True
    assert all(pid != "coding_mode" for pid, _, _ in list_profiles(path=cfg_path))

    # Re-import exported bundle and verify full restoration
    imp_cfg, imp_prof, imp_orb, imp_qk = import_configuration(export_path, path=cfg_path)
    assert imp_cfg.sensitivity == 21.0
    assert imp_prof.profile_id == "coding_mode"
    assert imp_prof.profile_name == "Coding Mode"
    assert imp_prof.layer_scheme == "zl_l"
    assert imp_prof.button_press[ButtonTrigger(Button.A, Layer.ZL)].label == "Command Palette"
    assert len(imp_orb) == len(orb)
    assert len(imp_qk) == len(qk)


def test_mouse_click_shortcut_roundtrip() -> None:
    from desktop_controller.bindings import format_shortcut_display, shortcut
    from desktop_controller.config_store import decode_action, encode_action

    act = shortcut("cmd+click", label="⌘Click")
    assert act.shortcut is not None
    assert act.shortcut.mouse_button == "left"
    assert format_shortcut_display(act.shortcut) == "⌘Click"

    encoded = encode_action(act)
    assert encoded["mouse_button"] == "left"
    decoded = decode_action(encoded)
    assert decoded is not None and decoded.shortcut is not None
    assert decoded.shortcut.mouse_button == "left"
    assert decoded.shortcut.modifiers == ("cmd",)
