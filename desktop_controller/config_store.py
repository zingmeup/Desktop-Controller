"""JSON persistence for AppConfig, MappingProfile overrides, and Quick-Action Orb items."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from desktop_controller.bindings import (
    BUILTIN_PROFILES,
    KEYCODES,
    ButtonTrigger,
    Layer,
    MappingProfile,
    OrbItem,
    StickZoneTrigger,
    create_profile,
    default_orb_items,
    default_quick_key_items,
    open_app,
    shortcut,
)
from desktop_controller.types import (
    ActionType,
    AppConfig,
    Button,
    InputAction,
    ShortcutSpec,
    StickMode,
)

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "desktop-controller" / "config.json"
_LEGACY_CONFIG_PATH = Path.home() / ".config" / "desktop-controller" / "config.json"


def _keycode_to_name(keycode: int) -> str:
    for name, code in KEYCODES.items():
        if code == keycode:
            return name
    return str(keycode)


def encode_action(act: InputAction) -> dict[str, Any]:
    """Serialize an InputAction into a JSON-friendly dictionary."""
    if act.action == ActionType.KEY_SHORTCUT and act.shortcut is not None:
        if act.shortcut.mouse_button:
            return {
                "kind": "shortcut",
                "keycode": -1,
                "mouse_button": act.shortcut.mouse_button,
                "modifiers": list(act.shortcut.modifiers),
                "combo": "+".join([*act.shortcut.modifiers, f"{act.shortcut.mouse_button}_click"]),
                "label": act.label,
            }
        return {
            "kind": "shortcut",
            "keycode": act.shortcut.keycode,
            "modifiers": list(act.shortcut.modifiers),
            "combo": "+".join([*act.shortcut.modifiers, _keycode_to_name(act.shortcut.keycode)]),
            "label": act.label,
        }
    if act.action == ActionType.OPEN_APP:
        return {"kind": "open_app", "app_name": act.app_name, "label": act.label}
    return {"kind": "action", "action": act.action.name, "label": act.label}


def decode_action(data: dict[str, Any]) -> InputAction | None:
    """Deserialize an InputAction dictionary, returning None if invalid."""
    kind = data.get("kind")
    label = str(data.get("label", ""))
    if kind == "shortcut":
        if ("keycode" in data and isinstance(data["keycode"], int)) or data.get("mouse_button"):
            mods = tuple(str(m) for m in data.get("modifiers", ()))
            label = str(data.get("label", ""))
            mouse_btn = str(data.get("mouse_button", ""))
            spec = ShortcutSpec(
                keycode=int(data.get("keycode", -1)),
                modifiers=mods,
                label=label,
                mouse_button=mouse_btn,
            )
            return InputAction(action=ActionType.KEY_SHORTCUT, shortcut=spec, label=label or "Shortcut")
        combo = str(data.get("combo", "")).strip()
        if not combo:
            return None
        try:
            return shortcut(combo, label=label or combo)
        except ValueError:
            return None
    if kind == "open_app":
        app_name = str(data.get("app_name", "")).strip()
        if not app_name:
            return None
        return open_app(app_name, label=label or app_name)
    if kind == "action":
        action_name = str(data.get("action", ""))
        try:
            act_type = ActionType[action_name]
        except KeyError:
            return None
        return InputAction(action=act_type, label=label or act_type.name.replace("_", " ").title())
    return None


def _decode_orb_list(raw_list: Any) -> list[OrbItem] | None:
    if not isinstance(raw_list, list) or not raw_list:
        return None
    parsed: list[OrbItem] = []
    for entry in raw_list:
        if not isinstance(entry, dict):
            continue
        act = decode_action(entry)
        if act is None:
            continue
        parsed.append(
            OrbItem(
                label=str(entry.get("label", act.label or "Action")),
                icon=str(entry.get("icon", "star")),
                action=act,
            )
        )
    return parsed or None


def _read_raw_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def _write_raw_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _encode_profile_overrides(profile: MappingProfile) -> dict[str, Any]:
    base_prof = create_profile(profile.base_profile_id)
    overrides: dict[str, dict[str, Any]] = {}
    for trig, act in profile.button_press.items():
        if base_prof.button_press.get(trig) != act:
            overrides[f"{trig.layer.name}:{trig.button.name}"] = encode_action(act)

    stick_zone_overrides: dict[str, dict[str, Any]] = {}
    for s_trig, act in profile.stick_zones.items():
        if base_prof.stick_zones.get(s_trig) != act:
            stick_zone_overrides[f"{s_trig.layer.name}:{s_trig.stick}:{s_trig.direction}"] = (
                encode_action(act)
            )

    stick_mode_overrides: dict[str, str] = {}
    for (stick_name, m_layer), mode in profile.stick_modes.items():
        if base_prof.stick_modes.get((stick_name, m_layer)) != mode:
            stick_mode_overrides[f"{m_layer.name}:{stick_name}"] = mode.name

    return {
        "button_overrides": overrides,
        "stick_zone_overrides": stick_zone_overrides,
        "stick_mode_overrides": stick_mode_overrides,
        "chord_overrides": {
            "+".join(sorted(b.name for b in chord)): encode_action(act)
            for chord, act in profile.chords.items()
        },
    }


def _apply_profile_overrides(profile: MappingProfile, raw: dict[str, Any]) -> None:
    overrides = raw.get("button_overrides")
    if isinstance(overrides, dict):
        for key, act_data in overrides.items():
            if not isinstance(key, str) or ":" not in key or not isinstance(act_data, dict):
                continue
            layer_name, btn_name = key.split(":", 1)
            try:
                layer = Layer[layer_name]
                btn = Button[btn_name]
            except KeyError:
                continue
            act = decode_action(act_data)
            if act is not None:
                profile.button_press[ButtonTrigger(btn, layer)] = act

    raw_sz = raw.get("stick_zone_overrides")
    if isinstance(raw_sz, dict):
        for key, act_data in raw_sz.items():
            if not isinstance(key, str) or key.count(":") != 2 or not isinstance(act_data, dict):
                continue
            layer_name, stick_name, direction = key.split(":", 2)
            try:
                layer = Layer[layer_name]
            except KeyError:
                continue
            act = decode_action(act_data)
            if (
                act is not None
                and stick_name in ("left", "right")
                and direction in ("up", "down", "left", "right")
            ):
                profile.stick_zones[StickZoneTrigger(stick_name, direction, layer)] = act

    raw_sm = raw.get("stick_mode_overrides")
    if isinstance(raw_sm, dict):
        for key, mode_name in raw_sm.items():
            if not isinstance(key, str) or ":" not in key or not isinstance(mode_name, str):
                continue
            layer_name, stick_name = key.split(":", 1)
            try:
                layer = Layer[layer_name]
                mode = StickMode[mode_name]
            except KeyError:
                continue
            if stick_name in ("left", "right"):
                profile.stick_modes[(stick_name, layer)] = mode

    raw_chords = raw.get("chord_overrides")
    if isinstance(raw_chords, dict):
        for key, act_data in raw_chords.items():
            if not isinstance(key, str) or not isinstance(act_data, dict):
                continue
            try:
                chord_btns = frozenset(Button[part.strip()] for part in key.split("+") if part.strip())
            except KeyError:
                continue
            act = decode_action(act_data)
            if act is not None and len(chord_btns) >= 2:
                profile.chords[chord_btns] = act


def _build_profile_from_raw(profile_id: str, raw: dict[str, Any]) -> MappingProfile:
    custom_meta = raw.get("custom_profiles")
    if (
        profile_id not in BUILTIN_PROFILES
        and isinstance(custom_meta, dict)
        and isinstance(custom_meta.get(profile_id), dict)
    ):
        meta = custom_meta[profile_id]
        base_id = str(meta.get("base_id", "default"))
        profile = create_profile(base_id)
        profile.profile_id = profile_id
        profile.profile_name = str(meta.get("name", profile_id))
        profile.base_profile_id = base_id if base_id in BUILTIN_PROFILES else "default"
    else:
        profile = create_profile(profile_id)

    profiles_map = raw.get("profiles")
    if isinstance(profiles_map, dict) and isinstance(profiles_map.get(profile.profile_id), dict):
        _apply_profile_overrides(profile, profiles_map[profile.profile_id])
    elif profile.profile_id == "default":
        _apply_profile_overrides(profile, raw)
    return profile


def list_profiles(path: Path = DEFAULT_CONFIG_PATH) -> list[tuple[str, str, bool]]:
    """Return [(profile_id, display_name, is_builtin), ...] for built-in and custom profiles."""
    items: list[tuple[str, str, bool]] = [
        (pid, label, True) for pid, (label, _) in BUILTIN_PROFILES.items()
    ]
    raw = _read_raw_json(path)
    custom_meta = raw.get("custom_profiles")
    if isinstance(custom_meta, dict):
        for pid, meta in custom_meta.items():
            if pid not in BUILTIN_PROFILES and isinstance(meta, dict):
                items.append((pid, str(meta.get("name", pid)), False))
    return items


def create_custom_profile(
    name: str,
    base_profile: MappingProfile,
    path: Path = DEFAULT_CONFIG_PATH,
) -> MappingProfile:
    """Clone base_profile into a new persisted custom profile and return it."""
    clean_name = name.strip() or "Custom Profile"
    slug = re.sub(r"[^a-z0-9]+", "_", clean_name.lower()).strip("_") or "custom"
    raw = _read_raw_json(path)
    custom_meta = (
        dict(raw.get("custom_profiles", {})) if isinstance(raw.get("custom_profiles"), dict) else {}
    )
    existing_ids = set(BUILTIN_PROFILES.keys()) | set(custom_meta.keys())
    pid = slug
    n = 2
    while pid in existing_ids:
        pid = f"{slug}_{n}"
        n += 1

    new_prof = MappingProfile(
        button_press=dict(base_profile.button_press),
        stick_zones=dict(base_profile.stick_zones),
        stick_modes=dict(base_profile.stick_modes),
        chords=dict(base_profile.chords),
        precision_layer=base_profile.precision_layer,
        profile_id=pid,
        profile_name=clean_name,
        base_profile_id=base_profile.base_profile_id,
        layer_scheme=base_profile.layer_scheme,
        left_click_button=base_profile.left_click_button,
        suppress_gyro_on_zl=base_profile.suppress_gyro_on_zl,
    )
    custom_meta[pid] = {
        "name": clean_name,
        "base_id": new_prof.base_profile_id,
    }
    profiles_map = dict(raw.get("profiles", {})) if isinstance(raw.get("profiles"), dict) else {}
    profiles_map[pid] = _encode_profile_overrides(new_prof)
    raw["custom_profiles"] = custom_meta
    raw["profiles"] = profiles_map
    _write_raw_json(path, raw)
    return new_prof


def delete_custom_profile(profile_id: str, path: Path = DEFAULT_CONFIG_PATH) -> bool:
    """Delete a custom profile from disk. Built-in profiles cannot be deleted."""
    if profile_id in BUILTIN_PROFILES:
        return False
    raw = _read_raw_json(path)
    custom_meta = raw.get("custom_profiles")
    if not isinstance(custom_meta, dict) or profile_id not in custom_meta:
        return False
    del custom_meta[profile_id]
    profiles_map = raw.get("profiles")
    if isinstance(profiles_map, dict):
        profiles_map.pop(profile_id, None)
    cfg_data = raw.get("config")
    if isinstance(cfg_data, dict) and cfg_data.get("active_profile") == profile_id:
        cfg_data["active_profile"] = "default"
    _write_raw_json(path, raw)
    return True


def save_settings(
    config: AppConfig,
    profile: MappingProfile,
    orb_items: list[OrbItem] | None = None,
    quick_key_items: list[OrbItem] | None = None,
    path: Path = DEFAULT_CONFIG_PATH,
) -> None:
    """Persist AppConfig, active & per-profile MappingProfile overrides, and Orb items to disk."""
    existing = _read_raw_json(path)
    profiles_map = (
        dict(existing.get("profiles", {})) if isinstance(existing.get("profiles"), dict) else {}
    )
    encoded_prof = _encode_profile_overrides(profile)
    profiles_map[profile.profile_id] = encoded_prof

    custom_meta = (
        dict(existing.get("custom_profiles", {}))
        if isinstance(existing.get("custom_profiles"), dict)
        else {}
    )
    if profile.profile_id not in BUILTIN_PROFILES:
        custom_meta[profile.profile_id] = {
            "name": profile.profile_name,
            "base_id": profile.base_profile_id,
        }

    payload: dict[str, Any] = {
        **existing,
        "config": asdict(config),
        "profiles": profiles_map,
        "custom_profiles": custom_meta,
    }
    if profile.profile_id == "default":
        payload.update(encoded_prof)
    if orb_items is not None:
        payload["orb_items"] = [
            {"label": it.label, "icon": it.icon, **encode_action(it.action)} for it in orb_items
        ]
    if quick_key_items is not None:
        payload["quick_key_items"] = [
            {"label": it.label, "icon": it.icon, **encode_action(it.action)}
            for it in quick_key_items
        ]
    _write_raw_json(path, payload)


def load_profile(profile_id: str, path: Path = DEFAULT_CONFIG_PATH) -> MappingProfile:
    """Load a named MappingProfile (built-in or custom) with persisted overrides applied."""
    return _build_profile_from_raw(profile_id, _read_raw_json(path))


def _apply_config_dict(config: AppConfig, cfg_data: object) -> None:
    if not isinstance(cfg_data, dict):
        return
    for field_name in asdict(config):
        if field_name in cfg_data:
            current = getattr(config, field_name)
            val = cfg_data[field_name]
            if isinstance(current, bool):
                setattr(config, field_name, bool(val))
            elif isinstance(current, float):
                setattr(config, field_name, float(val))
            elif isinstance(current, str):
                setattr(config, field_name, str(val))


def load_settings(
    path: Path = DEFAULT_CONFIG_PATH,
) -> tuple[AppConfig, MappingProfile, list[OrbItem], list[OrbItem]]:
    """Load AppConfig, MappingProfile, Orb items, and Quick Key items from disk."""
    config = AppConfig()
    orb_items = default_orb_items()
    quick_key_items = default_quick_key_items()
    raw = _read_raw_json(path)
    if not raw:
        return config, create_profile(config.active_profile), orb_items, quick_key_items

    _apply_config_dict(config, raw.get("config"))
    profile = _build_profile_from_raw(config.active_profile, raw)

    decoded_orb = _decode_orb_list(raw.get("orb_items"))
    if decoded_orb is not None:
        orb_items = decoded_orb

    decoded_qk = _decode_orb_list(raw.get("quick_key_items"))
    if decoded_qk is not None:
        quick_key_items = decoded_qk

    return config, profile, orb_items, quick_key_items


def export_configuration(
    config: AppConfig,
    profile: MappingProfile,
    orb_items: list[OrbItem],
    quick_key_items: list[OrbItem],
    export_path: Path,
) -> None:
    """Export a self-contained configuration bundle (AppConfig, Profile, Orbs) to JSON."""
    payload: dict[str, Any] = {
        "version": 1,
        "config": asdict(config),
        "profile": {
            "id": profile.profile_id,
            "name": profile.profile_name,
            "base_id": profile.base_profile_id,
            **_encode_profile_overrides(profile),
        },
        "orb_items": [
            {"label": it.label, "icon": it.icon, **encode_action(it.action)} for it in orb_items
        ],
        "quick_key_items": [
            {"label": it.label, "icon": it.icon, **encode_action(it.action)}
            for it in quick_key_items
        ],
    }
    _write_raw_json(export_path, payload)


def import_configuration(
    import_path: Path,
    path: Path = DEFAULT_CONFIG_PATH,
) -> tuple[AppConfig, MappingProfile, list[OrbItem], list[OrbItem]]:
    """Import a configuration JSON bundle, persist it, and return loaded state."""
    bundle = _read_raw_json(import_path)
    if not bundle:
        raise ValueError("Invalid or empty configuration file.")

    config = AppConfig()
    _apply_config_dict(config, bundle.get("config"))

    prof_data = bundle.get("profile")
    if isinstance(prof_data, dict):
        pid = str(prof_data.get("id", config.active_profile or "default"))
        base_id = str(prof_data.get("base_id", pid if pid in BUILTIN_PROFILES else "default"))
        profile = create_profile(base_id)
        profile.profile_id = pid
        profile.profile_name = str(prof_data.get("name", profile.profile_name))
        profile.base_profile_id = base_id if base_id in BUILTIN_PROFILES else "default"
        _apply_profile_overrides(profile, prof_data)
        config.active_profile = profile.profile_id
    else:
        profile = _build_profile_from_raw(config.active_profile, bundle)

    orb_items = _decode_orb_list(bundle.get("orb_items")) or default_orb_items()
    quick_key_items = _decode_orb_list(bundle.get("quick_key_items")) or default_quick_key_items()

    save_settings(config, profile, orb_items, quick_key_items, path=path)
    return config, profile, orb_items, quick_key_items
