"""Button & analog stick state machine backed by an extensible MappingProfile."""

from __future__ import annotations

import math

from desktop_controller.bindings import (
    ButtonTrigger,
    Layer,
    MappingProfile,
    StickZoneTrigger,
    default_mapping_profile,
)
from desktop_controller.types import (
    ActionType,
    AppConfig,
    Button,
    ControllerPacket,
    InputAction,
    StickMode,
)


class ControllerMapper:
    """Stateful mapper converting ControllerPackets into discrete & continuous InputActions."""

    _STICK_TRIGGER = 0.58
    _STICK_RELEASE = 0.35
    _CLICK_NUDGE_SETTLE_S = 0.08
    _ZL_ZR_SETTLE_S = 0.12

    def __init__(self, config: AppConfig, profile: MappingProfile | None = None) -> None:
        self.config = config
        self.profile = profile if profile is not None else default_mapping_profile()
        self._prev_buttons: frozenset[Button] = frozenset()
        self._left_mouse_held = False
        self._l_press_at: float | None = None
        self._stick_zone: dict[str, str | None] = {"left": None, "right": None}
        self._stick_next_repeat: dict[str, float] = {"left": 0.0, "right": 0.0}

        # Anti-interference state
        self._rstick_suppressed_until = 0.0
        self._lstick_suppressed_until = 0.0
        self._zl_zr_settle_until = 0.0
        self._prev_layer = Layer.BASE
        self._l3_peak_layer = Layer.BASE
        self._r3_peak_layer = Layer.BASE
        self._pointer_stick_active = False
        self._stick_chord_consumed = False
        self._active_chords: set[frozenset[Button]] = set()
        self._app_switcher_active = False
        self._app_switcher_hold_btn: Button | None = None

    def set_profile(self, profile: MappingProfile) -> None:
        """Switch the active MappingProfile and reset transient button/hold state."""
        self.profile = profile
        self.sync_buttons(self._prev_buttons)

    def reset(self) -> None:
        """Clear all transient hold, repeat, and anti-interference state."""
        self._prev_buttons = frozenset()
        self._left_mouse_held = False
        self._l_press_at = None
        self._stick_zone = {"left": None, "right": None}
        self._stick_next_repeat = {"left": 0.0, "right": 0.0}
        self._rstick_suppressed_until = 0.0
        self._lstick_suppressed_until = 0.0
        self._zl_zr_settle_until = 0.0
        self._prev_layer = Layer.BASE
        self._l3_peak_layer = Layer.BASE
        self._r3_peak_layer = Layer.BASE
        self._pointer_stick_active = False
        self._stick_chord_consumed = False
        self._active_chords.clear()
        self._app_switcher_active = False
        self._app_switcher_hold_btn = None

    def sync_buttons(self, buttons: frozenset[Button]) -> None:
        """Reset transient state while keeping held buttons synced to avoid re-triggering."""
        self.reset()
        self._prev_buttons = buttons

    def is_gyro_suppressed(self, now: float) -> bool:
        """Return True when gyro should pause (pointer stick steering or R3 settling)."""
        return (
            self._pointer_stick_active
            or Button.R3 in self._prev_buttons
            or now < self._rstick_suppressed_until
        )

    def is_precision_held(self) -> bool:
        """Return True when the configured precision_layer (or ZL+ZR) is active."""
        if self._prev_layer == self.profile.precision_layer:
            return True
        return (
            self.profile.precision_layer == Layer.ZL_ZR
            and Button.ZL in self._prev_buttons
            and Button.ZR in self._prev_buttons
        )

    def _active_layer(self, btns: frozenset[Button]) -> Layer:
        if self.profile.layer_scheme == "zl_l":
            has_zl = Button.ZL in btns
            has_l = Button.L in btns
            if has_zl and has_l:
                return Layer.ZL_L
            if has_zl:
                return Layer.ZL
            if has_l:
                return Layer.L
            return Layer.BASE
        has_zl = Button.ZL in btns
        has_zr = Button.ZR in btns
        if has_zl and has_zr:
            return Layer.ZL_ZR
        if has_zl:
            return Layer.ZL
        if has_zr:
            return Layer.ZR
        return Layer.BASE

    def _lookup_button(self, button: Button, layer: Layer) -> InputAction | None:
        return self.profile.button_press.get(ButtonTrigger(button, layer))

    def _map_scroll(
        self, lx: float, ly: float, action_type: ActionType = ActionType.SCROLL
    ) -> InputAction | None:
        mag = math.hypot(lx, ly)
        dz = self.config.scroll_deadzone
        if mag <= dz:
            return None
        scaled = ((mag - dz) / (1.0 - dz)) ** 1.6
        ux, uy = lx / mag, ly / mag
        dx = -ux * scaled * self.config.scroll_speed
        dy = uy * scaled * self.config.scroll_speed
        if self.config.scroll_flip_x:
            dx = -dx
        if self.config.scroll_flip_y:
            dy = -dy
        if abs(dx) < 0.5 and abs(dy) < 0.5:
            return None
        return InputAction(action=action_type, scroll_dx_dy=(dx, dy))

    def _map_stick_pointer(self, rx: float, ry: float, precision_held: bool) -> InputAction | None:
        mag = math.hypot(rx, ry)
        dz = self.config.stick_pointer_deadzone
        if mag <= dz:
            return None
        scaled = ((mag - dz) / (1.0 - dz)) ** 1.5
        ux, uy = rx / mag, ry / mag
        speed = self.config.stick_pointer_speed
        if precision_held:
            speed *= self.config.precision_scale
        dx = ux * scaled * speed
        dy = -uy * scaled * speed
        if self.config.stick_pointer_flip_x:
            dx = -dx
        if self.config.stick_pointer_flip_y:
            dy = -dy
        if abs(dx) < 0.15 and abs(dy) < 0.15:
            return None
        return InputAction(action=ActionType.MOVE_DELTA, delta_xy=(dx, dy))

    def _map_stick_zones(
        self, stick_name: str, x: float, y: float, now: float, layer: Layer
    ) -> InputAction | None:
        direction: str | None = None
        if abs(x) >= abs(y):
            if x >= self._STICK_TRIGGER:
                direction = "right"
            elif x <= -self._STICK_TRIGGER:
                direction = "left"
        else:
            if y >= self._STICK_TRIGGER:
                direction = "up"
            elif y <= -self._STICK_TRIGGER:
                direction = "down"

        if direction is None:
            if abs(x) < self._STICK_RELEASE and abs(y) < self._STICK_RELEASE:
                self._stick_zone[stick_name] = None
            return None

        act = self.profile.stick_zones.get(StickZoneTrigger(stick_name, direction, layer))
        if act is None or act.action == ActionType.UNASSIGNED:
            return None

        if direction != self._stick_zone[stick_name]:
            self._stick_zone[stick_name] = direction
            delay = 0.34 if direction in ("left", "right") else 0.22
            self._stick_next_repeat[stick_name] = now + delay
            return act

        if now >= self._stick_next_repeat[stick_name]:
            interval = 0.22 if direction in ("left", "right") else 0.14
            self._stick_next_repeat[stick_name] = now + interval
            return act

        return None

    def _map_text_arrows(
        self, stick_name: str, x: float, y: float, now: float, horizontal_only: bool = False
    ) -> InputAction | None:
        """Map stick deflections to keyboard arrow keys at text_nav_speed."""
        direction: str | None = None
        if horizontal_only or abs(x) >= abs(y):
            if x >= self._STICK_TRIGGER:
                direction = "right"
            elif x <= -self._STICK_TRIGGER:
                direction = "left"
        else:
            if y >= self._STICK_TRIGGER:
                direction = "up"
            elif y <= -self._STICK_TRIGGER:
                direction = "down"

        if direction is None:
            if abs(x) < self._STICK_RELEASE and (horizontal_only or abs(y) < self._STICK_RELEASE):
                self._stick_zone[stick_name] = None
            return None

        arrow_map = {
            "up": (ActionType.ARROW_UP, "Arrow Up"),
            "down": (ActionType.ARROW_DOWN, "Arrow Down"),
            "left": (ActionType.ARROW_LEFT, "Arrow Left"),
            "right": (ActionType.ARROW_RIGHT, "Arrow Right"),
        }
        spd = max(0.10, min(1.0, self.config.text_nav_speed))
        init_delay = 0.46 - spd * 0.28
        repeat_iv = 0.34 - spd * 0.27

        act_type, label = arrow_map[direction]
        if direction != self._stick_zone[stick_name]:
            self._stick_zone[stick_name] = direction
            self._stick_next_repeat[stick_name] = now + init_delay
            return InputAction(action=act_type, label=label)
        if now >= self._stick_next_repeat[stick_name]:
            self._stick_next_repeat[stick_name] = now + repeat_iv
            return InputAction(action=act_type, label=label)
        return None

    def _process_stick(
        self,
        stick_name: str,
        x: float,
        y: float,
        pkt: ControllerPacket,
        now: float,
        layer: Layer,
        actions: list[InputAction],
    ) -> None:
        click_btn = Button.L3 if stick_name == "left" else Button.R3
        suppressed_until = (
            self._lstick_suppressed_until if stick_name == "left" else self._rstick_suppressed_until
        )
        if click_btn in pkt.buttons or now < suppressed_until:
            return
        if layer == Layer.ZL and now < self._zl_zr_settle_until:
            return

        if stick_name == "left" and self._app_switcher_active:
            sw = self._map_text_arrows("left", x, y, now, horizontal_only=True)
            if sw is not None:
                actions.append(sw)
            return

        mode = self.profile.stick_modes.get((stick_name, layer), StickMode.NONE)
        if mode == StickMode.POINTER:
            ptr = self._map_stick_pointer(x, y, precision_held=self.is_precision_held())
            if ptr is not None:
                self._pointer_stick_active = True
                actions.append(ptr)
        elif mode in (StickMode.SCROLL, StickMode.CMD_SCROLL):
            scr = self._map_scroll(
                x,
                y,
                action_type=ActionType.CMD_SCROLL if mode == StickMode.CMD_SCROLL else ActionType.SCROLL,
            )
            if scr is not None:
                actions.append(scr)
        elif mode == StickMode.TEXT_ARROWS:
            arr = self._map_text_arrows(stick_name, x, y, now)
            if arr is not None:
                actions.append(arr)
        elif mode == StickMode.ZONES:
            zn = self._map_stick_zones(stick_name, x, y, now, layer)
            if zn is not None:
                actions.append(zn)

    def process(self, pkt: ControllerPacket, paused: bool = False) -> list[InputAction]:
        """Process one ControllerPacket and emit InputActions."""
        actions: list[InputAction] = []
        now = pkt.timestamp
        btns = pkt.buttons
        just_pressed = btns - self._prev_buttons
        just_released = self._prev_buttons - btns
        self._prev_buttons = btns

        combo_layer = Layer.ZL_L if self.profile.layer_scheme == "zl_l" else Layer.ZL_ZR
        layer = self._active_layer(btns)
        if self._prev_layer == combo_layer and layer != combo_layer:
            self._zl_zr_settle_until = now + self._ZL_ZR_SETTLE_S
        self._prev_layer = layer

        # HOME (Pause/Resume) always works even while paused
        if Button.HOME in just_pressed:
            home_act = self._lookup_button(Button.HOME, Layer.BASE)
            if home_act is not None and home_act.action != ActionType.UNASSIGNED:
                actions.append(home_act)
            return actions

        if paused:
            return actions

        if (
            self._app_switcher_active
            and self._app_switcher_hold_btn is not None
            and self._app_switcher_hold_btn in just_released
        ):
            self._app_switcher_active = False
            self._app_switcher_hold_btn = None
            actions.append(InputAction(ActionType.APP_SWITCHER_END, label="Switch App"))

        if Button.R3 in just_released:
            self._rstick_suppressed_until = now + self._CLICK_NUDGE_SETTLE_S
        if Button.L3 in just_released:
            self._lstick_suppressed_until = now + self._CLICK_NUDGE_SETTLE_S

        if Button.L3 in just_pressed:
            self._l3_peak_layer = layer
        elif Button.L3 in btns and layer == combo_layer:
            self._l3_peak_layer = combo_layer
        if Button.R3 in just_pressed:
            self._r3_peak_layer = layer
        elif Button.R3 in btns and layer == combo_layer:
            self._r3_peak_layer = combo_layer

        if Button.L3 in btns and Button.R3 in btns:
            if not self._stick_chord_consumed:
                self._stick_chord_consumed = True
                actions.append(InputAction(ActionType.RECALIBRATE_GYRO, label="Recalibrate Gyro"))
        else:
            if not self._stick_chord_consumed:
                if Button.L3 in just_released:
                    act = self._lookup_button(Button.L3, self._l3_peak_layer)
                    if act is None and self._l3_peak_layer != Layer.BASE:
                        act = self._lookup_button(Button.L3, Layer.BASE)
                    if act is not None and act.action != ActionType.UNASSIGNED:
                        actions.append(act)
                if Button.R3 in just_released:
                    act = self._lookup_button(Button.R3, self._r3_peak_layer)
                    if act is None and self._r3_peak_layer != Layer.BASE:
                        act = self._lookup_button(Button.R3, Layer.BASE)
                    if act is not None and act.action != ActionType.UNASSIGNED:
                        actions.append(act)
            if self._stick_chord_consumed and Button.L3 not in btns and Button.R3 not in btns:
                self._stick_chord_consumed = False

        # Left click on tap (<drag_hold_s), drag on hold (>=drag_hold_s) for configured click button
        click_btn = self.profile.left_click_button
        if click_btn in just_pressed:
            c_act = self._lookup_button(click_btn, layer) or self._lookup_button(
                click_btn, Layer.BASE
            )
            if c_act is not None and c_act.action in (ActionType.LEFT_CLICK, ActionType.LEFT_DOWN):
                self._l_press_at = now
            elif c_act is not None and c_act.action != ActionType.UNASSIGNED:
                actions.append(c_act)

        if (
            self._l_press_at is not None
            and not self._left_mouse_held
            and click_btn in btns
            and (now - self._l_press_at) >= self.config.drag_hold_s
        ):
            self._left_mouse_held = True
            actions.append(InputAction(ActionType.LEFT_DOWN, label="Drag Start"))

        if click_btn in just_released:
            if self._left_mouse_held:
                self._left_mouse_held = False
                actions.append(InputAction(ActionType.LEFT_UP, label="Drag End"))
            elif self._l_press_at is not None:
                actions.append(InputAction(ActionType.LEFT_CLICK, label="Left Click"))
            self._l_press_at = None

        suppressed_by_chord: set[Button] = set()
        for chord_btns, chord_act in self.profile.chords.items():
            if chord_btns.issubset(btns):
                if chord_btns not in self._active_chords:
                    self._active_chords.add(chord_btns)
                    if chord_act.action != ActionType.UNASSIGNED:
                        actions.append(chord_act)
                suppressed_by_chord.update(chord_btns)
            else:
                self._active_chords.discard(chord_btns)

        mod_buttons = (
            {Button.ZL, Button.L}
            if self.profile.layer_scheme == "zl_l"
            else {Button.ZL, Button.ZR}
        )
        skip_buttons = mod_buttons | {Button.L3, Button.R3, click_btn}
        for btn in just_pressed:
            if btn in suppressed_by_chord or btn in skip_buttons:
                continue
            if self._app_switcher_active and btn in (Button.DPAD_LEFT, Button.DPAD_RIGHT):
                actions.append(
                    InputAction(
                        ActionType.ARROW_LEFT if btn == Button.DPAD_LEFT else ActionType.ARROW_RIGHT,
                        label="Switcher Nav",
                    )
                )
                continue
            act = self._lookup_button(btn, layer)
            if act is None and btn == Button.R and layer != Layer.BASE:
                act = self._lookup_button(Button.R, Layer.BASE)
            if act is not None and act.action != ActionType.UNASSIGNED:
                if act.action == ActionType.APP_SWITCHER:
                    self._app_switcher_active = True
                    self._app_switcher_hold_btn = (
                        Button.ZL
                        if Button.ZL in btns
                        else (Button.ZR if Button.ZR in btns else None)
                    )
                actions.append(act)

        self._pointer_stick_active = False
        self._process_stick("left", pkt.left_stick[0], pkt.left_stick[1], pkt, now, layer, actions)
        self._process_stick("right", pkt.right_stick[0], pkt.right_stick[1], pkt, now, layer, actions)

        return actions
