"""Unit tests for ControllerMapper 4-layer bindings, sticks, chords, and anti-overlap."""

from desktop_controller.bindings import (
    ButtonTrigger,
    Layer,
    default_mapping_profile,
    find_mapping_conflicts,
    modifier_first_mapping_profile,
)
from desktop_controller.mapper import ControllerMapper
from desktop_controller.types import (
    ActionType,
    AppConfig,
    Button,
    ControllerPacket,
    InputAction,
    StickMode,
)


def test_left_click_tap_vs_hold_drag_on_l_bumper() -> None:
    mapper = ControllerMapper(AppConfig())

    # Short tap (< 0.22s) on L -> pure LEFT_CLICK on release
    assert mapper.process(ControllerPacket(timestamp=0.10, buttons=frozenset({Button.L}))) == []
    assert mapper.process(ControllerPacket(timestamp=0.20, buttons=frozenset({Button.L}))) == []
    assert [
        a.action for a in mapper.process(ControllerPacket(timestamp=0.25, buttons=frozenset()))
    ] == [ActionType.LEFT_CLICK]

    # Hold (>= 0.22s) on L -> LEFT_DOWN to drag, then LEFT_UP on release
    assert mapper.process(ControllerPacket(timestamp=1.00, buttons=frozenset({Button.L}))) == []
    assert [
        a.action for a in mapper.process(ControllerPacket(timestamp=1.25, buttons=frozenset({Button.L})))
    ] == [ActionType.LEFT_DOWN]
    assert [
        a.action for a in mapper.process(ControllerPacket(timestamp=1.40, buttons=frozenset()))
    ] == [ActionType.LEFT_UP]


def test_base_controls_orb_gyro_settings_and_text_arrows() -> None:
    mapper = ControllerMapper(AppConfig())

    assert [a.action for a in mapper.process(ControllerPacket(0.1, frozenset({Button.CAPTURE})))] == [
        ActionType.TOGGLE_DICTATION
    ]
    assert [a.action for a in mapper.process(ControllerPacket(0.2, frozenset({Button.MINUS})))] == [
        ActionType.TOGGLE_GYRO
    ]
    assert [a.action for a in mapper.process(ControllerPacket(0.3, frozenset({Button.PLUS})))] == [
        ActionType.QUICK_ORB_TOGGLE
    ]
    assert [a.action for a in mapper.process(ControllerPacket(0.4, frozenset({Button.R})))] == [
        ActionType.RIGHT_CLICK
    ]
    assert [a.action for a in mapper.process(ControllerPacket(0.45, frozenset({Button.Y})))] == [
        ActionType.KEY_SHORTCUT
    ]

    # L3 is unassigned on Base; L3+R3 chord still recalibrates gyro
    assert mapper.process(ControllerPacket(0.5, frozenset({Button.L3}))) == []
    assert mapper.process(ControllerPacket(0.55, frozenset())) == []

    # Base Left Stick -> Smooth 2D Scroll
    scrolls = mapper.process(ControllerPacket(0.7, frozenset(), left_stick=(0.0, 0.9)))
    assert [a.action for a in scrolls] == [ActionType.SCROLL]


def test_staggered_l3_r3_recalibrates_without_misfiring() -> None:
    mapper = ControllerMapper(AppConfig())

    assert mapper.process(ControllerPacket(0.10, frozenset({Button.L3}))) == []
    acts = mapper.process(ControllerPacket(0.12, frozenset({Button.L3, Button.R3})))
    assert [a.action for a in acts] == [ActionType.RECALIBRATE_GYRO]
    assert mapper.process(ControllerPacket(0.20, frozenset({Button.R3}))) == []
    assert mapper.process(ControllerPacket(0.22, frozenset())) == []


def test_home_pauses_and_blocks_other_actions() -> None:
    mapper = ControllerMapper(AppConfig())

    assert [a.action for a in mapper.process(ControllerPacket(0.1, frozenset({Button.HOME})))] == [
        ActionType.TOGGLE_PAUSE
    ]
    assert mapper.process(ControllerPacket(0.2, frozenset({Button.Y, Button.L})), paused=True) == []
    assert [
        a.action for a in mapper.process(ControllerPacket(0.3, frozenset({Button.HOME})), paused=True)
    ] == [ActionType.TOGGLE_PAUSE]


def test_zl_app_layer_scroll_back_fwd_tabs_and_zoom() -> None:
    mapper = ControllerMapper(AppConfig())

    acts = mapper.process(
        ControllerPacket(
            timestamp=1.0,
            buttons=frozenset({Button.ZL, Button.DPAD_UP, Button.A}),
            left_stick=(0.9, 0.0),
            right_stick=(0.9, 0.0),
        )
    )
    assert len(acts) == 2
    assert all(a.action == ActionType.KEY_SHORTCUT and a.shortcut is not None for a in acts)
    labels = {a.label for a in acts}
    assert "⌥UP" in labels
    assert "⇧W" in labels


def test_zr_window_layer_and_interactive_app_switcher() -> None:
    mapper = ControllerMapper(AppConfig())

    # ZR + Y/A/B -> Minimize / Maximize / Close Window
    assert [a.action for a in mapper.process(ControllerPacket(0.1, frozenset({Button.ZR, Button.Y})))] == [
        ActionType.MINIMIZE_WINDOW
    ]
    mapper.process(ControllerPacket(0.15, frozenset()))
    assert [a.action for a in mapper.process(ControllerPacket(0.2, frozenset({Button.ZR, Button.A})))] == [
        ActionType.MAXIMIZE_WINDOW
    ]
    mapper.process(ControllerPacket(0.25, frozenset()))

    # Hold ZR + tap X -> APP_SWITCHER, D-Pad Right -> ARROW_RIGHT, release ZR -> APP_SWITCHER_END
    assert [a.action for a in mapper.process(ControllerPacket(0.3, frozenset({Button.ZR, Button.X})))] == [
        ActionType.APP_SWITCHER
    ]
    assert [
        a.action for a in mapper.process(ControllerPacket(0.35, frozenset({Button.ZR, Button.DPAD_RIGHT})))
    ] == [ActionType.ARROW_RIGHT]
    assert [a.action for a in mapper.process(ControllerPacket(0.4, frozenset()))] == [
        ActionType.APP_SWITCHER_END
    ]


def test_zl_zr_system_layer_media_precision_and_settle_guard() -> None:
    mapper = ControllerMapper(AppConfig())

    acts = mapper.process(
        ControllerPacket(
            timestamp=1.0,
            buttons=frozenset({Button.ZL, Button.ZR}),
            left_stick=(0.0, 0.9),
            right_stick=(0.8, 0.0),
        )
    )
    assert mapper.is_precision_held() is True
    assert ActionType.VOLUME_UP in [a.action for a in acts]
    assert ActionType.MOVE_DELTA in [a.action for a in acts]

    # L (Left Click) works even while ZL+ZR Precision Mode is held
    mapper.process(ControllerPacket(1.02, frozenset({Button.ZL, Button.ZR, Button.L})))
    l_rel = mapper.process(ControllerPacket(1.05, frozenset({Button.ZL, Button.ZR})))
    assert ActionType.LEFT_CLICK in [a.action for a in l_rel]

    # ZL + ZR + L3 -> PLAY_PAUSE even if ZL/ZR releases slightly before L3
    mapper.process(ControllerPacket(1.10, frozenset({Button.ZL, Button.ZR, Button.L3})))
    mapper.process(ControllerPacket(1.12, frozenset({Button.L3})))
    rel = mapper.process(ControllerPacket(1.15, frozenset()))
    assert [a.action for a in rel] == [ActionType.PLAY_PAUSE]

    # Staggered release from ZL+ZR -> ZL suppresses ZL Back/Forward for 120ms
    mapper.process(ControllerPacket(2.00, frozenset({Button.ZL, Button.ZR}), right_stick=(0.9, 0.0)))
    staggered = mapper.process(ControllerPacket(2.04, frozenset({Button.ZL}), right_stick=(0.9, 0.0)))
    assert ActionType.APP_FORWARD not in [a.action for a in staggered]


def test_custom_chord_and_duplicate_conflict_detection() -> None:
    prof = default_mapping_profile()
    prof.bind_chord(frozenset({Button.X, Button.Y}), InputAction(ActionType.MUTE_AUDIO, label="Mute"))
    prof.bind_button(Button.X, InputAction(ActionType.UNASSIGNED, label="Unassigned"))
    mapper = ControllerMapper(AppConfig(), profile=prof)

    assert mapper.process(ControllerPacket(0.05, frozenset({Button.X}))) == []
    mapper.process(ControllerPacket(0.08, frozenset()))

    acts = mapper.process(ControllerPacket(0.10, frozenset({Button.X, Button.Y})))
    assert [a.action for a in acts] == [ActionType.MUTE_AUDIO]

    assert find_mapping_conflicts(prof, Layer.BASE) == {}
    prof.bind_button(Button.A, InputAction(ActionType.TOGGLE_DICTATION, label="Dictation"))
    conflicts = find_mapping_conflicts(prof, Layer.BASE)
    assert ButtonTrigger(Button.A, Layer.BASE) in conflicts
    assert ButtonTrigger(Button.CAPTURE, Layer.BASE) in conflicts


def test_custom_shortcut_binding_interface() -> None:
    profile = default_mapping_profile()
    profile.bind_shortcut(Button.X, "cmd+shift+4", label="Screenshot", layer=Layer.ZL)
    mapper = ControllerMapper(AppConfig(), profile=profile)

    acts = mapper.process(ControllerPacket(timestamp=0.1, buttons=frozenset({Button.ZL, Button.X})))
    assert len(acts) == 1
    assert acts[0].action == ActionType.KEY_SHORTCUT
    assert acts[0].shortcut is not None
    assert acts[0].shortcut.modifiers == ("cmd", "shift")
    assert acts[0].label == "Screenshot"


def test_configurable_stick_mode_and_drag_hold() -> None:
    prof = default_mapping_profile()
    prof.bind_stick_mode("left", Layer.BASE, StickMode.POINTER)
    prof.bind_stick_mode("right", Layer.BASE, StickMode.SCROLL)
    mapper = ControllerMapper(AppConfig(drag_hold_s=0.10), profile=prof)

    acts = mapper.process(
        ControllerPacket(0.10, frozenset(), left_stick=(0.8, 0.0), right_stick=(0.0, 0.8))
    )
    assert [a.action for a in acts] == [ActionType.MOVE_DELTA, ActionType.SCROLL]

    # With drag_hold_s=0.10, holding L for 0.12s enters drag
    assert mapper.process(ControllerPacket(0.20, frozenset({Button.L}))) == []
    drag = mapper.process(ControllerPacket(0.32, frozenset({Button.L})))
    assert [a.action for a in drag] == [ActionType.LEFT_DOWN]


def test_modifier_first_profile_layers_and_precision() -> None:
    prof = modifier_first_mapping_profile()
    mapper = ControllerMapper(AppConfig(), profile=prof)

    # Base: R tap -> LEFT_CLICK, ZR -> RIGHT_CLICK, X -> SPACE, Y -> TAB
    assert mapper.process(ControllerPacket(0.10, frozenset({Button.R}))) == []
    assert [a.action for a in mapper.process(ControllerPacket(0.15, frozenset()))] == [
        ActionType.LEFT_CLICK
    ]
    assert [a.action for a in mapper.process(ControllerPacket(0.20, frozenset({Button.ZR})))] == [
        ActionType.RIGHT_CLICK
    ]
    assert {
        a.action for a in mapper.process(ControllerPacket(0.25, frozenset({Button.X, Button.Y})))
    } == {ActionType.SPACE, ActionType.TAB}
    mapper.process(ControllerPacket(0.28, frozenset()))

    # ZL (Cmd): ZL+LeftStick -> CMD_SCROLL, ZL+R -> CMD_LEFT_CLICK, ZL+Y -> APP_SWITCHER
    zl_scroll = mapper.process(
        ControllerPacket(0.29, frozenset({Button.ZL}), left_stick=(0.0, 0.9))
    )
    assert [a.action for a in zl_scroll] == [ActionType.CMD_SCROLL]

    zl_acts = mapper.process(
        ControllerPacket(0.30, frozenset({Button.ZL, Button.R, Button.Y}))
    )
    zl_types = [a.action for a in zl_acts]
    assert ActionType.CMD_LEFT_CLICK in zl_types
    assert ActionType.APP_SWITCHER in zl_types

    # Releasing ZL ends APP_SWITCHER
    rel_zl = mapper.process(ControllerPacket(0.35, frozenset()))
    assert ActionType.APP_SWITCHER_END in [a.action for a in rel_zl]

    # L (Ctrl): L+LeftStick -> TEXT_ARROWS, L+DPAD_LEFT -> DESKTOP_LEFT
    l_acts = mapper.process(
        ControllerPacket(0.40, frozenset({Button.L, Button.DPAD_LEFT}), left_stick=(0.9, 0.0))
    )
    l_types = [a.action for a in l_acts]
    assert ActionType.DESKTOP_LEFT in l_types
    assert ActionType.ARROW_RIGHT in l_types

    # ZL+L (System): ZL+L+LeftStick -> VOLUME_UP, ZL+L+L3 -> PLAY_PAUSE on release
    sys_vol = mapper.process(
        ControllerPacket(0.48, frozenset({Button.ZL, Button.L}), left_stick=(0.0, 0.9))
    )
    assert ActionType.VOLUME_UP in [a.action for a in sys_vol]
    mapper.process(ControllerPacket(0.50, frozenset({Button.ZL, Button.L, Button.L3})))
    sys_rel = mapper.process(ControllerPacket(0.55, frozenset({Button.ZL, Button.L})))
    assert [a.action for a in sys_rel] == [ActionType.PLAY_PAUSE]

    # ZL+ZR still engages Precision Mode
    mapper.process(ControllerPacket(0.60, frozenset({Button.ZL, Button.ZR})))
    assert mapper.is_precision_held() is True
