"""Native macOS 4-section Sidebar Settings app following Apple HIG & Accessibility."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from pathlib import Path

import AppKit
import Foundation
import objc

from desktop_controller.bindings import (
    ASSIGNABLE_ACTION_GROUPS,
    ASSIGNABLE_ACTIONS,
    BUILTIN_PROFILES,
    DPAD_PRESETS,
    MAX_ORB_ITEMS,
    ButtonTrigger,
    Layer,
    MappingProfile,
    OrbItem,
    StickZoneTrigger,
    apply_dpad_preset,
    create_profile,
    default_orb_items,
    default_quick_key_items,
    detect_dpad_preset,
    find_mapping_conflicts,
    format_chord_name,
    format_shortcut_display,
    layers_for_scheme,
    open_app,
)
from desktop_controller.config_store import (
    create_custom_profile,
    delete_custom_profile,
    export_configuration,
    import_configuration,
    list_profiles,
    load_profile,
    save_settings,
)
from desktop_controller.panels.controller_panel import ControllerPanel
from desktop_controller.panels.pointer_panel import PointerPanel
from desktop_controller.panels.ui_helpers import (
    BUTTON_DISPLAY_NAMES as _BUTTON_DISPLAY_NAMES,
)
from desktop_controller.panels.ui_helpers import (
    DPAD_BUTTONS as _DPAD_BUTTONS,
)
from desktop_controller.panels.ui_helpers import (
    FACE_SHOULDER_BUTTONS as _FACE_SHOULDER_BUTTONS,
)
from desktop_controller.panels.ui_helpers import (
    STICK_MODE_HINTS as _STICK_MODE_HINTS,
)
from desktop_controller.panels.ui_helpers import (
    STICK_MODES as _STICK_MODES,
)
from desktop_controller.panels.ui_helpers import (
    SYSTEM_BUTTONS as _SYSTEM_BUTTONS,
)
from desktop_controller.panels.ui_helpers import (
    FlippedView as _FlippedView,
)
from desktop_controller.panels.ui_helpers import (
    action_shortcut_hint as _action_shortcut_hint,
)
from desktop_controller.panels.ui_helpers import (
    add_divider as _shared_add_divider,
)
from desktop_controller.panels.ui_helpers import (
    add_keycap_pill as _shared_add_keycap_pill,
)
from desktop_controller.panels.ui_helpers import (
    make_card as _shared_make_card,
)
from desktop_controller.panels.ui_helpers import (
    section_header as _shared_section_header,
)
from desktop_controller.types import (
    ActionType,
    AppConfig,
    Button,
    InputAction,
    ShortcutSpec,
    StickMode,
)
from desktop_controller.ui_widgets import (
    ControllerMapPopover,
    IconGridPopover,
    ShortcutRecorderController,
)

_SIDEBAR_SECTIONS = [
    ("controller", "Controller", "gamecontroller"),
    ("mapping", "Button Mapping", "keyboard"),
    ("pointer", "Pointer & Feel", "cursorarrow.motionlines"),
    ("quick", "Quick Action", "circle.grid.cross"),
]


class _SettingsTarget(Foundation.NSObject):
    def initWithOwner_(self, owner: SettingsWindow):
        self = objc.super(_SettingsTarget, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    @objc.IBAction
    def onSelectSection_(self, sender) -> None:
        self.owner.select_section(int(sender.tag()))

    @objc.IBAction
    def onCommand_(self, sender) -> None:
        cmd = str(sender.representedObject() or "")
        if cmd:
            self.owner._emit_command(cmd)

    @objc.IBAction
    def onProfileChanged_(self, sender) -> None:
        self.owner._handle_profile_changed(sender)

    @objc.IBAction
    def onProfileAddRemove_(self, sender) -> None:
        if int(sender.selectedSegment()) == 0:
            self.owner._add_custom_profile()
        else:
            self.owner._remove_custom_profile()

    @objc.IBAction
    def onImportConfig_(self, sender) -> None:
        self.owner._import_config()

    @objc.IBAction
    def onExportConfig_(self, sender) -> None:
        self.owner._export_config()

    @objc.IBAction
    def onMappingPopupChanged_(self, sender) -> None:
        self.owner._handle_mapping_popup(sender)

    @objc.IBAction
    def onStickModeChanged_(self, sender) -> None:
        self.owner._handle_stick_mode_changed(sender)

    @objc.IBAction
    def onDpadPresetChanged_(self, sender) -> None:
        self.owner._handle_dpad_preset_changed(sender)

    @objc.IBAction
    def onRecordMappingShortcut_(self, sender) -> None:
        self.owner._record_mapping_shortcut(sender)

    @objc.IBAction
    def onOpenComboCapture_(self, sender) -> None:
        self.owner._open_combo_capture(sender)

    @objc.IBAction
    def onRemoveCustomRow_(self, sender) -> None:
        self.owner._remove_custom_row(int(sender.tag()))

    @objc.IBAction
    def onResetMapping_(self, sender) -> None:
        self.owner._reset_mapping_layer()

    @objc.IBAction
    def onOrbModeChanged_(self, sender) -> None:
        self.owner._handle_orb_mode_changed()

    @objc.IBAction
    def onOrbAddRemove_(self, sender) -> None:
        if int(sender.selectedSegment()) == 0:
            self.owner._add_orb_row()
        else:
            self.owner._remove_selected_orb_row()

    @objc.IBAction
    def onSelectOrbRow_(self, sender) -> None:
        self.owner._select_orb_row(int(sender.tag()))

    @objc.IBAction
    def onOrbIconClick_(self, sender) -> None:
        self.owner._open_orb_icon_grid(int(sender.tag()), sender)

    @objc.IBAction
    def onOrbLabelChanged_(self, sender) -> None:
        self.owner._commit_orb_changes()

    @objc.IBAction
    def onOrbPopupChanged_(self, sender) -> None:
        self.owner._handle_orb_popup(sender)

    @objc.IBAction
    def onOrbTargetClick_(self, sender) -> None:
        self.owner._handle_orb_target_click(int(sender.tag()), sender)

    @objc.IBAction
    def onResetOrb_(self, sender) -> None:
        self.owner._reset_orb_defaults()

    @objc.IBAction
    def onPreviewOrb_(self, sender) -> None:
        cmd = "preview_quick_key_orb" if self.owner._is_quick_key_mode() else "preview_orb"
        self.owner._emit_command(cmd)


class SettingsWindow:
    """Native macOS 4-section Sidebar Preferences window with instant apply & save."""

    _W = 800.0
    _H = 590.0
    _SIDEBAR_W = 196.0

    def __init__(
        self,
        config: AppConfig,
        profile: MappingProfile,
        orb_items: list[OrbItem] | None = None,
        quick_key_items: list[OrbItem] | None = None,
        on_command: Callable[[str], None] | None = None,
        on_orb_updated: Callable[[list[OrbItem]], None] | None = None,
        on_quick_key_updated: Callable[[list[OrbItem]], None] | None = None,
        on_profile_changed: Callable[[MappingProfile], None] | None = None,
    ) -> None:
        self.config = config
        self.profile = profile
        self.orb_items = orb_items if orb_items is not None else default_orb_items()
        self.quick_key_items = (
            quick_key_items if quick_key_items is not None else default_quick_key_items()
        )
        self._on_command = on_command
        self._on_orb_updated = on_orb_updated
        self._on_quick_key_updated = on_quick_key_updated
        self._on_profile_changed = on_profile_changed
        self._target = _SettingsTarget.alloc().initWithOwner_(self)
        self._icon_popover = IconGridPopover()
        self._controller_map_popover = ControllerMapPopover()
        self._recorder = ShortcutRecorderController()

        self._sidebar_btns: list[AppKit.NSButton] = []
        self._pages: list[AppKit.NSView] = []
        self._active_section = 0

        self._sidebar_status_lbl: AppKit.NSTextField | None = None
        self._sidebar_dot: AppKit.NSBox | None = None

        self._profile_popup: AppKit.NSPopUpButton | None = None
        self._profile_add_rm: AppKit.NSSegmentedControl | None = None
        self._profile_ids: list[str] = []
        self._mapping_scroll: AppKit.NSScrollView | None = None
        self._mapping_doc: _FlippedView | None = None
        self._mapping_rows: list[
            tuple[
                ButtonTrigger | frozenset[Button] | StickZoneTrigger,
                AppKit.NSPopUpButton,
                AppKit.NSButton,
            ]
        ] = []
        self._stick_mode_popups: dict[tuple[str, Layer], AppKit.NSPopUpButton] = {}
        self._dpad_preset_popups: dict[Layer, AppKit.NSPopUpButton] = {}
        self._custom_removable_keys: list[ButtonTrigger | frozenset[Button]] = []

        self._orb_scroll: AppKit.NSScrollView | None = None
        self._orb_doc: _FlippedView | None = None
        self._orb_mode_seg: AppKit.NSSegmentedControl | None = None
        self._orb_add_rm: AppKit.NSSegmentedControl | None = None
        self._orb_selected_idx: int | None = None
        self._orb_count_lbl: AppKit.NSTextField | None = None
        self._orb_rows: list[
            tuple[AppKit.NSTextField, AppKit.NSButton, AppKit.NSPopUpButton, AppKit.NSButton]
        ] = []

        rect = AppKit.NSMakeRect(0.0, 0.0, self._W, self._H)
        style = (
            AppKit.NSWindowStyleMaskTitled
            | AppKit.NSWindowStyleMaskClosable
            | AppKit.NSWindowStyleMaskMiniaturizable
            | AppKit.NSWindowStyleMaskFullSizeContentView
        )
        win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            rect, style, AppKit.NSBackingStoreBuffered, False
        )
        win.setTitle_("Desktop Controller")
        win.setTitlebarAppearsTransparent_(True)
        win.setTitleVisibility_(AppKit.NSWindowTitleHidden)
        win.setReleasedWhenClosed_(False)
        win.setAutorecalculatesKeyViewLoop_(True)
        win.center()

        root = AppKit.NSView.alloc().initWithFrame_(rect)
        root.addSubview_(self._build_sidebar())

        content_w = self._W - self._SIDEBAR_W
        content_rect = AppKit.NSMakeRect(self._SIDEBAR_W, 0.0, content_w, self._H)
        self._content_host = AppKit.NSView.alloc().initWithFrame_(content_rect)
        root.addSubview_(self._content_host)

        self._controller_panel = ControllerPanel(
            self.config, self._notify_and_save, self._emit_command
        )
        self._pointer_panel = PointerPanel(self.config, self._notify_and_save)

        self._pages = [
            self._controller_panel.build(content_w, self._H),
            self._build_mapping_page(content_w, self._H),
            self._pointer_panel.build(content_w, self._H),
            self._build_quick_page(content_w, self._H),
        ]
        for page in self._pages:
            self._content_host.addSubview_(page)

        self.select_section(0)
        win.setContentView_(root)
        self._window = win

    def show(self) -> None:
        """Sync controls to current config and bring the Settings window to the front."""
        self._sync_controls()
        AppKit.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self._window.makeKeyAndOrderFront_(None)

    def update_live_status(self, connected: bool, paused: bool, battery: int) -> None:
        """Refresh live controller connection, battery, and accessibility labels."""
        self._controller_panel.update_live_status(connected, paused, battery)
        if self._sidebar_status_lbl is not None:
            state_txt = "Paused" if paused else ("Connected" if connected else "Searching…")
            bat_txt = f" · {battery}/8" if connected else ""
            self._sidebar_status_lbl.setStringValue_(f"Controller\n{state_txt}{bat_txt}")
        if self._sidebar_dot is not None:
            dot_color = (
                AppKit.NSColor.systemOrangeColor()
                if paused
                else (
                    AppKit.NSColor.systemGreenColor()
                    if connected
                    else AppKit.NSColor.tertiaryLabelColor()
                )
            )
            self._sidebar_dot.setFillColor_(dot_color)

    @property
    def is_capturing_gamepad(self) -> bool:
        """Return True while waiting for a controller button press in Button Mapping."""
        return self._controller_map_popover.is_open

    def feed_controller_packet(self, btns: frozenset[Button]) -> None:
        """Forward live controller presses to the interactive map popover."""
        if self._controller_map_popover.is_open:
            self._controller_map_popover.feed_buttons(btns)

    def select_section(self, idx: int) -> None:
        """Switch the active sidebar section and stop any in-progress shortcut recording."""
        self._recorder.stop()
        self._controller_map_popover.close()
        self._active_section = idx
        for i, page in enumerate(self._pages):
            page.setHidden_(i != idx)
        for i, btn in enumerate(self._sidebar_btns):
            selected = i == idx
            btn.setState_(AppKit.NSControlStateValueOn if selected else AppKit.NSControlStateValueOff)
            layer = btn.layer()
            if layer is not None:
                bg = (
                    AppKit.NSColor.controlAccentColor().colorWithAlphaComponent_(0.16)
                    if selected
                    else AppKit.NSColor.clearColor()
                )
                layer.setBackgroundColor_(bg.CGColor())
            btn.setContentTintColor_(
                AppKit.NSColor.controlAccentColor() if selected else AppKit.NSColor.labelColor()
            )

    def _emit_command(self, cmd: str) -> None:
        if self._on_command is not None:
            self._on_command(cmd)

    def _notify_and_save(self) -> None:
        save_settings(self.config, self.profile, self.orb_items, self.quick_key_items)

    # --- Sidebar ---

    def _build_sidebar(self) -> AppKit.NSView:
        sb_rect = AppKit.NSMakeRect(0.0, 0.0, self._SIDEBAR_W, self._H)
        sb = AppKit.NSVisualEffectView.alloc().initWithFrame_(sb_rect)
        sb.setMaterial_(AppKit.NSVisualEffectMaterialSidebar)
        sb.setBlendingMode_(AppKit.NSVisualEffectBlendingModeBehindWindow)
        sb.setState_(AppKit.NSVisualEffectStateActive)

        hdr = AppKit.NSTextField.labelWithString_("Desktop Controller")
        hdr.setFont_(AppKit.NSFont.systemFontOfSize_weight_(13.5, AppKit.NSFontWeightSemibold))
        hdr.setFrame_(AppKit.NSMakeRect(18.0, self._H - 64.0, self._SIDEBAR_W - 28.0, 20.0))
        sb.addSubview_(hdr)

        y = self._H - 106.0
        for idx, (_, title, symbol_name) in enumerate(_SIDEBAR_SECTIONS):
            btn = AppKit.NSButton.alloc().initWithFrame_(
                AppKit.NSMakeRect(10.0, y, self._SIDEBAR_W - 20.0, 32.0)
            )
            btn.setBordered_(False)
            btn.setButtonType_(AppKit.NSButtonTypeToggle)
            btn.setTitle_(f"  {title}")
            btn.setFont_(AppKit.NSFont.systemFontOfSize_weight_(13.0, AppKit.NSFontWeightMedium))
            btn.setAlignment_(AppKit.NSTextAlignmentLeft)
            btn.setWantsLayer_(True)
            layer = btn.layer()
            if layer is not None:
                layer.setCornerRadius_(7.0)
            img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol_name, title)
            if img is not None:
                img.setTemplate_(True)
                btn.setImage_(img)
                btn.setImagePosition_(AppKit.NSImageLeft)
            btn.setTag_(idx)
            btn.setTarget_(self._target)
            btn.setAction_("onSelectSection:")
            btn.setAccessibilityLabel_(f"{title} section")
            sb.addSubview_(btn)
            self._sidebar_btns.append(btn)
            y -= 36.0

        dot = AppKit.NSBox.alloc().initWithFrame_(AppKit.NSMakeRect(18.0, 32.0, 8.0, 8.0))
        dot.setBoxType_(AppKit.NSBoxCustom)
        dot.setBorderWidth_(0.0)
        dot.setCornerRadius_(4.0)
        dot.setFillColor_(AppKit.NSColor.tertiaryLabelColor())
        sb.addSubview_(dot)
        self._sidebar_dot = dot

        status_lbl = AppKit.NSTextField.labelWithString_("Controller\nSearching…")
        status_lbl.setFont_(AppKit.NSFont.systemFontOfSize_(11.0))
        status_lbl.setTextColor_(AppKit.NSColor.secondaryLabelColor())
        status_lbl.setFrame_(AppKit.NSMakeRect(32.0, 14.0, self._SIDEBAR_W - 42.0, 34.0))
        sb.addSubview_(status_lbl)
        self._sidebar_status_lbl = status_lbl
        return sb

    # --- HIG Card & Typography Helpers ---

    @staticmethod
    def _section_header(view: AppKit.NSView, title: str, y: float, w: float) -> None:
        _shared_section_header(view, title, y, w)

    @staticmethod
    def _card(view: AppKit.NSView, x: float, y: float, w: float, h: float) -> AppKit.NSBox:
        return _shared_make_card(view, x, y, w, h)

    @staticmethod
    def _add_divider(card: AppKit.NSBox, y: float, w: float) -> None:
        _shared_add_divider(card, y, w)

    # --- 2. Button Mapping Page (Single Unified List, Instant Auto-Save) ---

    def _build_mapping_page(self, w: float, h: float) -> AppKit.NSView:
        view = AppKit.NSView.alloc().initWithFrame_(AppKit.NSMakeRect(0.0, 0.0, w, h))
        self._section_header(view, "Button Mapping", h - 58.0, w)

        prof_popup = AppKit.NSPopUpButton.alloc().initWithFrame_pullsDown_(
            AppKit.NSMakeRect(w - 28.0 - 240.0, h - 58.0, 240.0, 26.0), False
        )
        prof_popup.setTarget_(self._target)
        prof_popup.setAction_("onProfileChanged:")
        prof_popup.setAccessibilityLabel_("Mapping profile selector")
        view.addSubview_(prof_popup)
        self._profile_popup = prof_popup

        scroll_w = w - 56.0
        scroll_h = h - 130.0
        scroll = AppKit.NSScrollView.alloc().initWithFrame_(
            AppKit.NSMakeRect(28.0, 60.0, scroll_w, scroll_h)
        )
        scroll.setHasVerticalScroller_(True)
        scroll.setDrawsBackground_(False)
        scroll.setBorderType_(AppKit.NSNoBorder)
        doc = _FlippedView.alloc().initWithFrame_(
            AppKit.NSMakeRect(0.0, 0.0, scroll_w - 16.0, scroll_h)
        )
        scroll.setDocumentView_(doc)
        view.addSubview_(scroll)
        self._mapping_scroll = scroll
        self._mapping_doc = doc

        prof_add_rm = AppKit.NSSegmentedControl.segmentedControlWithLabels_trackingMode_target_action_(
            ["+", "−"],
            AppKit.NSSegmentSwitchTrackingMomentary,
            self._target,
            "onProfileAddRemove:",
        )
        prof_add_rm.setAccessibilityLabel_("Add or remove custom profile")
        prof_add_rm.setFrame_(AppKit.NSMakeRect(28.0, 21.0, 60.0, 26.0))
        view.addSubview_(prof_add_rm)
        self._profile_add_rm = prof_add_rm
        self._rebuild_profile_popup()

        imp_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Import…", self._target, "onImportConfig:"
        )
        imp_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
        imp_btn.setAccessibilityLabel_("Import full configuration from JSON file")
        imp_btn.setToolTip_("Import full configuration (settings, profiles & orbs)")
        imp_btn.setFrame_(AppKit.NSMakeRect(96.0, 20.0, 76.0, 28.0))
        view.addSubview_(imp_btn)

        exp_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Export…", self._target, "onExportConfig:"
        )
        exp_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
        exp_btn.setAccessibilityLabel_("Export full configuration to JSON file")
        exp_btn.setToolTip_("Export full configuration (settings, profiles & orbs)")
        exp_btn.setFrame_(AppKit.NSMakeRect(178.0, 20.0, 76.0, 28.0))
        view.addSubview_(exp_btn)

        self._rebuild_mapping_rows()

        reset_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Reset Profile Defaults", self._target, "onResetMapping:"
        )
        reset_btn.setFrame_(AppKit.NSMakeRect(w - 28.0 - 175.0, 20.0, 175.0, 28.0))
        view.addSubview_(reset_btn)
        return view

    @staticmethod
    def _add_keycap_pill(parent: AppKit.NSView, x: float, y: float, w: float, text: str) -> None:
        _shared_add_keycap_pill(parent, x, y, w, text)

    def _add_mapping_card_rows(
        self,
        card: AppKit.NSBox,
        card_w: float,
        entries: list[tuple[ButtonTrigger | frozenset[Button] | StickZoneTrigger, str, bool]],
        conflicts: dict[ButtonTrigger | frozenset[Button], str],
        start_y: float = 4.0,
    ) -> None:
        row_h = 36.0
        y = start_y
        for idx, (key, name, is_removable) in enumerate(entries):
            if isinstance(key, frozenset):
                act = self.profile.chords.get(key)
            elif isinstance(key, StickZoneTrigger):
                act = self.profile.stick_zones.get(
                    key, InputAction(action=ActionType.UNASSIGNED, label="Unassigned")
                )
            else:
                act = self.profile.button_press.get(
                    key, InputAction(action=ActionType.UNASSIGNED, label="Unassigned")
                )
            conflict_msg = conflicts.get(key, "") if not isinstance(key, StickZoneTrigger) else ""

            lbl = AppKit.NSTextField.labelWithString_(name)
            lbl.setFont_(AppKit.NSFont.systemFontOfSize_weight_(12.5, AppKit.NSFontWeightMedium))
            if conflict_msg:
                lbl.setTextColor_(AppKit.NSColor.systemRedColor())
            lbl.setFrame_(AppKit.NSMakeRect(14.0, y + 8.0, 114.0, 20.0))
            card.addSubview_(lbl)

            popup = AppKit.NSPopUpButton.alloc().initWithFrame_pullsDown_(
                AppKit.NSMakeRect(132.0, y + 6.0, 192.0, 24.0), False
            )
            self._populate_action_popup(popup, self._target)
            popup.setTarget_(self._target)
            popup.setAction_("onMappingPopupChanged:")
            popup.setAccessibilityLabel_(f"Action for {name}")
            card.addSubview_(popup)

            rec_btn = AppKit.NSButton.buttonWithTitle_target_action_(
                "Record Shortcut", self._target, "onRecordMappingShortcut:"
            )
            rec_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
            rec_btn.setControlSize_(AppKit.NSControlSizeSmall)
            rec_btn.setAccessibilityLabel_(f"Record custom shortcut for {name}")
            rec_btn.setFrame_(AppKit.NSMakeRect(332.0, y + 6.0, 102.0, 24.0))
            card.addSubview_(rec_btn)

            if act is None or act.action != ActionType.KEY_SHORTCUT:
                self._add_keycap_pill(card, 332.0, y + 7.0, 102.0, _action_shortcut_hint(act))

            if is_removable and not isinstance(key, StickZoneTrigger):
                rm_idx = len(self._custom_removable_keys)
                self._custom_removable_keys.append(key)
                rm_btn = AppKit.NSButton.alloc().initWithFrame_(
                    AppKit.NSMakeRect(card_w - 30.0, y + 7.0, 22.0, 22.0)
                )
                rm_btn.setBordered_(False)
                rm_btn.setTitle_("")
                rm_img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
                    "minus.circle", f"Remove {name}"
                )
                if rm_img is not None:
                    rm_img.setTemplate_(True)
                    rm_btn.setImage_(rm_img)
                rm_btn.setTag_(rm_idx)
                rm_btn.setTarget_(self._target)
                rm_btn.setAction_("onRemoveCustomRow:")
                rm_btn.setAccessibilityLabel_(f"Remove {name}")
                card.addSubview_(rm_btn)

            if conflict_msg:
                cx = 440.0
                max_cw = (card_w - 36.0 - cx) if is_removable else (card_w - 8.0 - cx)
                c_lbl = AppKit.NSTextField.labelWithString_(conflict_msg)
                c_lbl.setFont_(AppKit.NSFont.systemFontOfSize_(10.5))
                c_lbl.setTextColor_(AppKit.NSColor.systemRedColor())
                c_lbl.setToolTip_(conflict_msg)
                c_lbl.setLineBreakMode_(AppKit.NSLineBreakByTruncatingTail)
                c_lbl.setFrame_(AppKit.NSMakeRect(cx, y + 10.0, max(20.0, max_cw), 16.0))
                card.addSubview_(c_lbl)

            if idx < len(entries) - 1:
                div = AppKit.NSBox.alloc().initWithFrame_(
                    AppKit.NSMakeRect(14.0, y + row_h - 1.0, card_w - 28.0, 1.0)
                )
                div.setBoxType_(AppKit.NSBoxSeparator)
                card.addSubview_(div)

            if act is not None:
                self._set_mapping_row(popup, rec_btn, act)
            self._mapping_rows.append((key, popup, rec_btn))
            y += row_h

    def _rebuild_mapping_rows(
        self,
        scroll_to_key: ButtonTrigger | frozenset[Button] | StickZoneTrigger | None = None,
        reset_scroll: bool = False,
    ) -> None:
        if self._mapping_doc is None:
            return
        self._recorder.stop()

        saved_y = 0.0
        if self._mapping_scroll is not None and not reset_scroll:
            saved_y = float(self._mapping_scroll.contentView().bounds().origin.y)

        for sub in list(self._mapping_doc.subviews()):
            sub.removeFromSuperview()
        self._mapping_rows.clear()
        self._stick_mode_popups.clear()
        self._dpad_preset_popups.clear()
        self._custom_removable_keys.clear()

        doc_w = float(self._mapping_doc.frame().size.width)
        card_w = doc_w - 4.0
        row_h = 36.0

        def _make_flipped_card(y_top: float, card_h: float) -> AppKit.NSBox:
            assert self._mapping_doc is not None
            box = AppKit.NSBox.alloc().initWithFrame_(AppKit.NSMakeRect(2.0, y_top, card_w, card_h))
            box.setBoxType_(AppKit.NSBoxCustom)
            box.setCornerRadius_(10.0)
            box.setBorderWidth_(0.8)
            box.setBorderColor_(AppKit.NSColor.separatorColor())
            box.setFillColor_(AppKit.NSColor.controlBackgroundColor().colorWithAlphaComponent_(0.55))
            box.setContentViewMargins_(AppKit.NSMakeSize(0.0, 0.0))
            box.setContentView_(_FlippedView.alloc().initWithFrame_(AppKit.NSMakeRect(0.0, 0.0, card_w, card_h)))
            self._mapping_doc.addSubview_(box)
            return box

        def _add_hdr(title: str, y_pos: float) -> None:
            assert self._mapping_doc is not None
            hl = AppKit.NSTextField.labelWithString_(title)
            hl.setFont_(AppKit.NSFont.systemFontOfSize_weight_(12.0, AppKit.NSFontWeightSemibold))
            hl.setTextColor_(AppKit.NSColor.secondaryLabelColor())
            hl.setFrame_(AppKit.NSMakeRect(6.0, y_pos, 220.0, 18.0))
            self._mapping_doc.addSubview_(hl)

        def _add_sub_hdr(title: str, y_pos: float) -> None:
            assert self._mapping_doc is not None
            hl = AppKit.NSTextField.labelWithString_(title)
            hl.setFont_(AppKit.NSFont.systemFontOfSize_weight_(11.5, AppKit.NSFontWeightMedium))
            hl.setTextColor_(AppKit.NSColor.tertiaryLabelColor())
            hl.setFrame_(AppKit.NSMakeRect(6.0, y_pos, 220.0, 16.0))
            self._mapping_doc.addSubview_(hl)

        y = 4.0

        mod_pair = (
            {Button.ZL, Button.L} if self.profile.layer_scheme == "zl_l" else {Button.ZL, Button.ZR}
        )
        standard_buttons = set(_FACE_SHOULDER_BUTTONS) | set(_DPAD_BUTTONS) | set(_SYSTEM_BUTTONS)

        # Single unified list: Base -> ZL -> ZR -> ZL + ZR (with sub-cards per layer)
        for layer, layer_title in layers_for_scheme(self.profile.layer_scheme):
            conflicts = find_mapping_conflicts(self.profile, layer)
            _add_hdr(layer_title, y)
            y += 22.0

            # Sub-card 1: Analog Sticks
            _add_sub_hdr("Analog Sticks", y)
            y += 18.0
            stick_zone_entries: list[tuple[ButtonTrigger | frozenset[Button] | StickZoneTrigger, str, bool]] = []
            for stick_name, prefix in (("left", "L-Stick"), ("right", "R-Stick")):
                if self.profile.stick_modes.get((stick_name, layer), StickMode.NONE) == StickMode.ZONES:
                    for direction in ("up", "down", "left", "right"):
                        stick_zone_entries.append(
                            (
                                StickZoneTrigger(stick=stick_name, direction=direction, layer=layer),
                                f"{prefix} {direction.title()}",
                                False,
                            )
                        )
            stick_card_h = (2 + len(stick_zone_entries)) * row_h + 8.0
            stick_card = _make_flipped_card(y, stick_card_h)
            sy = 4.0
            for s_idx, (stick_name, label) in enumerate((("left", "Left Stick"), ("right", "Right Stick"))):
                s_lbl = AppKit.NSTextField.labelWithString_(label)
                s_lbl.setFont_(AppKit.NSFont.systemFontOfSize_weight_(12.5, AppKit.NSFontWeightMedium))
                s_lbl.setFrame_(AppKit.NSMakeRect(14.0, sy + 8.0, 114.0, 20.0))
                stick_card.addSubview_(s_lbl)

                s_popup = AppKit.NSPopUpButton.alloc().initWithFrame_pullsDown_(
                    AppKit.NSMakeRect(132.0, sy + 6.0, 192.0, 24.0), False
                )
                for title, _ in _STICK_MODES:
                    s_popup.addItemWithTitle_(title)
                cur_mode = self.profile.stick_modes.get((stick_name, layer), StickMode.NONE)
                m_idx = next((i for i, (_, m) in enumerate(_STICK_MODES) if m == cur_mode), 0)
                s_popup.selectItemAtIndex_(m_idx)
                s_popup.setTarget_(self._target)
                s_popup.setAction_("onStickModeChanged:")
                s_popup.setAccessibilityLabel_(f"Stick role for {label} on {layer_title}")
                stick_card.addSubview_(s_popup)
                self._stick_mode_popups[(stick_name, layer)] = s_popup

                self._add_keycap_pill(stick_card, 332.0, sy + 7.0, 102.0, _STICK_MODE_HINTS.get(cur_mode, "—"))
                if s_idx == 0 or stick_zone_entries:
                    div = AppKit.NSBox.alloc().initWithFrame_(
                        AppKit.NSMakeRect(14.0, sy + row_h - 1.0, card_w - 28.0, 1.0)
                    )
                    div.setBoxType_(AppKit.NSBoxSeparator)
                    stick_card.addSubview_(div)
                sy += row_h
            if stick_zone_entries:
                self._add_mapping_card_rows(
                    stick_card, card_w, stick_zone_entries, conflicts, start_y=sy
                )
            y += stick_card_h + 10.0

            # Sub-card 2: Face & Shoulders (consistent across all layers, excluding active layer modifiers unless bound)
            face_entries: list[tuple[ButtonTrigger | frozenset[Button] | StickZoneTrigger, str, bool]] = [
                (ButtonTrigger(btn, layer), _BUTTON_DISPLAY_NAMES.get(btn, btn.name), False)
                for btn in _FACE_SHOULDER_BUTTONS
                if btn not in mod_pair or ButtonTrigger(btn, layer) in self.profile.button_press
            ]
            if face_entries:
                _add_sub_hdr("Face & Shoulders", y)
                y += 18.0
                fc_h = len(face_entries) * row_h + 8.0
                fc = _make_flipped_card(y, fc_h)
                self._add_mapping_card_rows(fc, card_w, face_entries, conflicts)
                y += fc_h + 10.0

            # Sub-card 3: D-Pad (with 4-Way Preset selector, consistent across all layers)
            dpad_entries: list[tuple[ButtonTrigger | frozenset[Button] | StickZoneTrigger, str, bool]] = [
                (ButtonTrigger(btn, layer), _BUTTON_DISPLAY_NAMES.get(btn, btn.name), False)
                for btn in _DPAD_BUTTONS
            ]
            _add_sub_hdr("D-Pad", y)
            dpad_preset_popup = AppKit.NSPopUpButton.alloc().initWithFrame_pullsDown_(
                AppKit.NSMakeRect(card_w - 208.0, y - 4.0, 210.0, 22.0), False
            )
            dpad_preset_popup.setControlSize_(AppKit.NSControlSizeSmall)
            dpad_preset_popup.addItemWithTitle_("Preset: Custom")
            for pname, _ in DPAD_PRESETS:
                dpad_preset_popup.addItemWithTitle_(pname)
            cur_preset = detect_dpad_preset(self.profile, layer)
            p_idx = (
                next((i + 1 for i, (pn, _) in enumerate(DPAD_PRESETS) if pn == cur_preset), 0)
                if cur_preset is not None
                else 0
            )
            dpad_preset_popup.selectItemAtIndex_(p_idx)
            dpad_preset_popup.setTarget_(self._target)
            dpad_preset_popup.setAction_("onDpadPresetChanged:")
            dpad_preset_popup.setAccessibilityLabel_(f"D-Pad 4-way preset for {layer_title}")
            self._mapping_doc.addSubview_(dpad_preset_popup)
            self._dpad_preset_popups[layer] = dpad_preset_popup
            y += 18.0
            dc_h = len(dpad_entries) * row_h + 8.0
            dc = _make_flipped_card(y, dc_h)
            self._add_mapping_card_rows(dc, card_w, dpad_entries, conflicts)
            y += dc_h + 10.0

            # Sub-card 4: System (consistent across all layers)
            sys_entries: list[tuple[ButtonTrigger | frozenset[Button] | StickZoneTrigger, str, bool]] = [
                (ButtonTrigger(btn, layer), _BUTTON_DISPLAY_NAMES.get(btn, btn.name), False)
                for btn in _SYSTEM_BUTTONS
            ]
            if sys_entries:
                _add_sub_hdr("System", y)
                y += 18.0
                sc_h = len(sys_entries) * row_h + 8.0
                sc = _make_flipped_card(y, sc_h)
                self._add_mapping_card_rows(sc, card_w, sys_entries, conflicts)
                y += sc_h + 10.0

            # Sub-card 5: Custom Single-Button Captures on this layer (buttons outside standard groups)
            extra_entries: list[tuple[ButtonTrigger | frozenset[Button] | StickZoneTrigger, str, bool]] = [
                (trig, _BUTTON_DISPLAY_NAMES.get(trig.button, trig.button.name), True)
                for trig in sorted(self.profile.button_press.keys(), key=lambda t: t.button.name)
                if trig.layer == layer and trig.button not in standard_buttons
            ]
            if extra_entries:
                _add_sub_hdr("Custom Inputs", y)
                y += 18.0
                ec_h = len(extra_entries) * row_h + 8.0
                ec = _make_flipped_card(y, ec_h)
                self._add_mapping_card_rows(ec, card_w, extra_entries, conflicts)
                y += ec_h + 10.0

            y += 8.0

        # Final Section: Custom Combinations (multi-button chords)
        base_conflicts = find_mapping_conflicts(self.profile, Layer.BASE)
        chord_entries: list[tuple[ButtonTrigger | frozenset[Button] | StickZoneTrigger, str, bool]] = [
            (chord, format_chord_name(chord), True)
            for chord in sorted(self.profile.chords.keys(), key=format_chord_name)
        ]

        _add_hdr("Custom Combinations", y)
        cap_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "+ Capture Combo…", self._target, "onOpenComboCapture:"
        )
        cap_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
        cap_btn.setControlSize_(AppKit.NSControlSizeSmall)
        cap_btn.setAccessibilityLabel_("Open interactive controller map to capture button combo")
        cap_btn.setFrame_(AppKit.NSMakeRect(card_w - 134.0, y - 3.0, 136.0, 24.0))
        self._mapping_doc.addSubview_(cap_btn)
        y += 24.0

        cc_h = max(44.0, len(chord_entries) * row_h + 8.0)
        cc = _make_flipped_card(y, cc_h)
        if chord_entries:
            self._add_mapping_card_rows(cc, card_w, chord_entries, base_conflicts)
        else:
            empty_lbl = AppKit.NSTextField.labelWithString_(
                "No custom combinations yet. Click “+ Capture Combo…” to add one."
            )
            empty_lbl.setFont_(AppKit.NSFont.systemFontOfSize_(12.0))
            empty_lbl.setTextColor_(AppKit.NSColor.secondaryLabelColor())
            empty_lbl.setFrame_(AppKit.NSMakeRect(14.0, 13.0, card_w - 28.0, 18.0))
            cc.addSubview_(empty_lbl)
        y += cc_h + 10.0

        min_h = (
            float(self._mapping_scroll.bounds().size.height)
            if self._mapping_scroll is not None
            else 350.0
        )
        doc_h = max(min_h, y)
        self._mapping_doc.setFrameSize_(AppKit.NSMakeSize(doc_w, doc_h))

        if self._mapping_scroll is not None:
            clip = self._mapping_scroll.contentView()
            if scroll_to_key is not None:
                self._mapping_doc.scrollRectToVisible_(AppKit.NSMakeRect(0.0, y - cc_h - 30.0, doc_w, cc_h + 30.0))
            else:
                clip_h = float(clip.bounds().size.height)
                max_y = max(0.0, doc_h - clip_h)
                clamped_y = max(0.0, min(max_y, saved_y))
                clip.scrollToPoint_(AppKit.NSMakePoint(0.0, clamped_y))
                self._mapping_scroll.reflectScrolledClipView_(clip)

    @staticmethod
    def _populate_action_popup(
        popup: AppKit.NSPopUpButton,
        target: _SettingsTarget,
        action_sel: str = "onMappingPopupChanged:",
        top_items: tuple[tuple[str, ActionType], ...] = (
            ("Unassigned", ActionType.UNASSIGNED),
            ("Custom Shortcut…", ActionType.KEY_SHORTCUT),
        ),
        exclude_actions: frozenset[ActionType] = frozenset(),
    ) -> None:
        menu = AppKit.NSMenu.alloc().initWithTitle_("")
        for title, at in top_items:
            item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
            item.setRepresentedObject_((popup, at.name))
            menu.addItem_(item)
        menu.addItem_(AppKit.NSMenuItem.separatorItem())

        for group_title, group_items in ASSIGNABLE_ACTION_GROUPS:
            filtered = [(t, at) for t, at in group_items if at not in exclude_actions]
            if not filtered:
                continue
            parent_item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                group_title, None, ""
            )
            sub = AppKit.NSMenu.alloc().initWithTitle_(group_title)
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

    @staticmethod
    def _find_menu_item_for_action(
        menu: AppKit.NSMenu | None, action_name: str
    ) -> AppKit.NSMenuItem | None:
        if menu is None:
            return None
        for item in menu.itemArray():
            rep = item.representedObject()
            if isinstance(rep, tuple) and len(rep) == 2 and rep[1] == action_name:
                return item
            if item.hasSubmenu():
                found = SettingsWindow._find_menu_item_for_action(item.submenu(), action_name)
                if found is not None:
                    return found
        return None

    @staticmethod
    def _set_mapping_row(
        popup: AppKit.NSPopUpButton, rec_btn: AppKit.NSButton, act: InputAction
    ) -> None:
        target_item = SettingsWindow._find_menu_item_for_action(popup.menu(), act.action.name)
        if target_item is None:
            target_item = SettingsWindow._find_menu_item_for_action(
                popup.menu(), ActionType.KEY_SHORTCUT.name
            )
        if target_item is not None:
            if target_item.menu() == popup.menu():
                popup.selectItem_(target_item)
            else:
                popup.selectItem_(None)
                popup.setTitle_(target_item.title())
        is_custom = act.action == ActionType.KEY_SHORTCUT
        rec_btn.setHidden_(not is_custom)
        if is_custom and act.shortcut is not None:
            rec_btn.setTitle_(format_shortcut_display(act.shortcut))
        else:
            rec_btn.setTitle_("Record Shortcut")

    def _set_mapping_action(
        self, key: ButtonTrigger | frozenset[Button] | StickZoneTrigger, act: InputAction
    ) -> None:
        if isinstance(key, frozenset):
            self.profile.chords[key] = act
        elif isinstance(key, StickZoneTrigger):
            self.profile.stick_zones[key] = act
        else:
            self.profile.button_press[key] = act

    def _handle_stick_mode_changed(self, sender) -> None:
        for (stick_name, layer), popup in self._stick_mode_popups.items():
            if popup == sender:
                idx = int(popup.indexOfSelectedItem())
                if 0 <= idx < len(_STICK_MODES):
                    _, mode = _STICK_MODES[idx]
                    self.profile.bind_stick_mode(stick_name, layer, mode)
                    self._notify_and_save()
                    self._rebuild_mapping_rows()
                return

    def _handle_dpad_preset_changed(self, sender) -> None:
        for layer, popup in self._dpad_preset_popups.items():
            if popup == sender:
                idx = int(popup.indexOfSelectedItem())
                if idx <= 0 or idx - 1 >= len(DPAD_PRESETS):
                    return
                preset_name, _ = DPAD_PRESETS[idx - 1]
                if apply_dpad_preset(self.profile, layer, preset_name):
                    self._notify_and_save()
                    self._rebuild_mapping_rows()
                return

    def _handle_mapping_popup(self, sender) -> None:
        if isinstance(sender, AppKit.NSMenuItem):
            rep = sender.representedObject()
            if not (isinstance(rep, tuple) and len(rep) == 2):
                return
            target_popup, act_name = rep
            sel_title = str(sender.title())
        else:
            target_popup = sender
            sel_item = sender.selectedItem()
            if sel_item is None:
                return
            rep = sel_item.representedObject()
            if not (isinstance(rep, tuple) and len(rep) == 2):
                return
            _, act_name = rep
            sel_title = str(sel_item.title())

        for key, popup, rec_btn in self._mapping_rows:
            if popup != target_popup:
                continue
            try:
                act_type = ActionType[str(act_name)]
            except KeyError:
                return
            title = next((t for t, at in ASSIGNABLE_ACTIONS if at == act_type), sel_title)
            is_custom = act_type == ActionType.KEY_SHORTCUT
            rec_btn.setHidden_(not is_custom)
            if is_custom:
                self._record_mapping_shortcut(rec_btn)
            else:
                self._set_mapping_action(key, InputAction(action=act_type, label=title))
                self._notify_and_save()
                self._rebuild_mapping_rows()
            return

    def _record_mapping_shortcut(self, rec_btn: AppKit.NSButton) -> None:
        for key, _, btn in self._mapping_rows:
            if btn == rec_btn:
                def _on_done(
                    spec: ShortcutSpec,
                    target_key: ButtonTrigger | frozenset[Button] | StickZoneTrigger = key,
                ) -> None:
                    self._set_mapping_action(
                        target_key,
                        InputAction(action=ActionType.KEY_SHORTCUT, shortcut=spec, label=spec.label),
                    )
                    self._notify_and_save()
                    self._rebuild_mapping_rows()

                self._recorder.start(rec_btn, _on_done)
                return

    def _open_combo_capture(self, anchor: AppKit.NSView) -> None:
        def _on_combo(combo: frozenset[Button]) -> None:
            mod_pair = (
                (Button.ZL, Button.L) if self.profile.layer_scheme == "zl_l" else (Button.ZL, Button.ZR)
            )
            non_mod = [b for b in combo if b not in mod_pair]
            if not non_mod:
                return
            if len(non_mod) >= 2:
                chord = frozenset(non_mod)
                if chord not in self.profile.chords:
                    self.profile.chords[chord] = InputAction(
                        action=ActionType.UNASSIGNED, label="Unassigned"
                    )
                    self._notify_and_save()
                self._rebuild_mapping_rows(scroll_to_key=chord)
            else:
                btn = non_mod[0]
                has_zl = Button.ZL in combo
                if self.profile.layer_scheme == "zl_l":
                    has_l = Button.L in combo
                    layer = (
                        Layer.ZL_L
                        if (has_zl and has_l)
                        else (Layer.ZL if has_zl else (Layer.L if has_l else Layer.BASE))
                    )
                else:
                    has_zr = Button.ZR in combo
                    layer = (
                        Layer.ZL_ZR
                        if (has_zl and has_zr)
                        else (Layer.ZL if has_zl else (Layer.ZR if has_zr else Layer.BASE))
                    )
                trig = ButtonTrigger(btn, layer)
                if trig not in self.profile.button_press:
                    self.profile.button_press[trig] = InputAction(
                        action=ActionType.UNASSIGNED, label="Unassigned"
                    )
                    self._notify_and_save()
                self._rebuild_mapping_rows(scroll_to_key=trig)

        self._controller_map_popover.show_relative_to(anchor, _on_combo)

    def _remove_custom_row(self, rm_idx: int) -> None:
        if not (0 <= rm_idx < len(self._custom_removable_keys)):
            return
        key = self._custom_removable_keys[rm_idx]
        if isinstance(key, frozenset):
            self.profile.chords.pop(key, None)
        elif isinstance(key, ButtonTrigger):
            self.profile.button_press.pop(key, None)
        self._notify_and_save()
        self._rebuild_mapping_rows()

    def _rebuild_profile_popup(self) -> None:
        if self._profile_popup is None:
            return
        self._profile_popup.removeAllItems()
        entries = list_profiles()
        self._profile_ids = [pid for pid, _, _ in entries]
        for _pid, title, is_builtin in entries:
            self._profile_popup.addItemWithTitle_(title if is_builtin else f"{title} (Custom)")
        p_idx = (
            self._profile_ids.index(self.profile.profile_id)
            if self.profile.profile_id in self._profile_ids
            else 0
        )
        self._profile_popup.selectItemAtIndex_(p_idx)
        if self._profile_add_rm is not None:
            is_custom = (
                0 <= p_idx < len(entries) and not entries[p_idx][2]
            )
            self._profile_add_rm.setEnabled_forSegment_(is_custom, 1)

    def _apply_loaded_profile(self, new_prof: MappingProfile) -> None:
        self.config.active_profile = new_prof.profile_id
        self.profile = new_prof
        if self._on_profile_changed is not None:
            self._on_profile_changed(new_prof)
        self._rebuild_profile_popup()
        self._notify_and_save()
        self._rebuild_mapping_rows(reset_scroll=True)

    def _handle_profile_changed(self, sender) -> None:
        idx = int(sender.indexOfSelectedItem())
        if not (0 <= idx < len(self._profile_ids)):
            return
        new_id = self._profile_ids[idx]
        if new_id == self.profile.profile_id:
            return
        self._notify_and_save()
        self._apply_loaded_profile(load_profile(new_id))

    def _add_custom_profile(self) -> None:
        alert = AppKit.NSAlert.alloc().init()
        alert.setMessageText_("New Custom Profile")
        alert.setInformativeText_(
            f"Clone “{self.profile.profile_name}” into a new custom configuration:"
        )
        alert.addButtonWithTitle_("Create")
        alert.addButtonWithTitle_("Cancel")
        field = AppKit.NSTextField.alloc().initWithFrame_(AppKit.NSMakeRect(0.0, 0.0, 240.0, 24.0))
        field.setPlaceholderString_("e.g. Coding, Video Editing…")
        field.setStringValue_("Custom Profile")
        alert.setAccessoryView_(field)
        if alert.runModal() != AppKit.NSAlertFirstButtonReturn:
            return
        name = str(field.stringValue()).strip() or "Custom Profile"
        self._notify_and_save()
        new_prof = create_custom_profile(name, self.profile)
        self._apply_loaded_profile(new_prof)

    def _remove_custom_profile(self) -> None:
        if self.profile.profile_id in BUILTIN_PROFILES:
            return
        alert = AppKit.NSAlert.alloc().init()
        alert.setMessageText_(f"Delete “{self.profile.profile_name}”?")
        alert.setInformativeText_("This custom profile and its button overrides will be removed.")
        alert.addButtonWithTitle_("Delete")
        alert.addButtonWithTitle_("Cancel")
        if alert.runModal() != AppKit.NSAlertFirstButtonReturn:
            return
        if delete_custom_profile(self.profile.profile_id):
            self._apply_loaded_profile(load_profile("default"))

    def _export_config(self) -> None:
        panel = AppKit.NSSavePanel.savePanel()
        panel.setTitle_("Export Configuration")
        panel.setAllowedFileTypes_(["json"])
        panel.setNameFieldStringValue_(f"joystick-{self.profile.profile_id}.json")
        if panel.runModal() == AppKit.NSModalResponseOK and panel.URL() is not None:
            export_configuration(
                self.config,
                self.profile,
                self.orb_items,
                self.quick_key_items,
                Path(str(panel.URL().path())),
            )

    def _import_config(self) -> None:
        panel = AppKit.NSOpenPanel.openPanel()
        panel.setTitle_("Import Configuration")
        panel.setCanChooseFiles_(True)
        panel.setCanChooseDirectories_(False)
        panel.setAllowsMultipleSelection_(False)
        panel.setAllowedFileTypes_(["json"])
        if panel.runModal() != AppKit.NSModalResponseOK or panel.URL() is None:
            return
        try:
            new_cfg, new_prof, new_orb, new_qk = import_configuration(Path(str(panel.URL().path())))
        except Exception as exc:
            err = AppKit.NSAlert.alloc().init()
            err.setMessageText_("Could Not Import Configuration")
            err.setInformativeText_(str(exc) or "The selected file is not a valid configuration.")
            err.addButtonWithTitle_("OK")
            err.runModal()
            return
        for key, val in vars(new_cfg).items():
            setattr(self.config, key, val)
        self.orb_items[:] = new_orb
        self.quick_key_items[:] = new_qk
        if self._on_orb_updated is not None:
            self._on_orb_updated(self.orb_items)
        if self._on_quick_key_updated is not None:
            self._on_quick_key_updated(self.quick_key_items)
        self._sync_controls()
        self._rebuild_orb_rows(reset_scroll=True)
        self._apply_loaded_profile(new_prof)

    def _reset_mapping_layer(self) -> None:
        fresh = create_profile(self.profile.base_profile_id)
        self.profile.button_press = dict(fresh.button_press)
        self.profile.stick_zones = dict(fresh.stick_zones)
        self.profile.stick_modes = dict(fresh.stick_modes)
        self.profile.chords = dict(fresh.chords)
        self._rebuild_mapping_rows(reset_scroll=True)
        self._notify_and_save()

    def _sync_controls(self) -> None:
        self._controller_panel.sync_controls()
        self._pointer_panel.sync_controls()

    def _reset_pointer_defaults(self) -> None:
        self._pointer_panel.reset_defaults()

    # --- 4. Quick Action & Quick Key Page ---

    def _is_quick_key_mode(self) -> bool:
        return self._orb_mode_seg is not None and int(self._orb_mode_seg.selectedSegment()) == 1

    def _active_orb_list(self) -> list[OrbItem]:
        return self.quick_key_items if self._is_quick_key_mode() else self.orb_items

    def _build_quick_page(self, w: float, h: float) -> AppKit.NSView:
        view = AppKit.NSView.alloc().initWithFrame_(AppKit.NSMakeRect(0.0, 0.0, w, h))
        self._section_header(view, "Quick Action", h - 58.0, w)

        mode_seg = AppKit.NSSegmentedControl.segmentedControlWithLabels_trackingMode_target_action_(
            ["Quick Action (L3)", "Quick Key"],
            AppKit.NSSegmentSwitchTrackingSelectOne,
            self._target,
            "onOrbModeChanged:",
        )
        mode_seg.setSelectedSegment_(0)
        mode_seg.setAccessibilityLabel_("Orb mode selector")
        mode_seg.setFrame_(AppKit.NSMakeRect(w - 28.0 - 220.0, h - 58.0, 220.0, 26.0))
        view.addSubview_(mode_seg)
        self._orb_mode_seg = mode_seg

        hdr_y = h - 92.0
        for col_x, col_w, col_title in (
            (38.0, 26.0, "#"),
            (66.0, 108.0, "Label"),
            (180.0, 38.0, "Icon"),
            (224.0, 162.0, "Action"),
            (392.0, 100.0, "App / Shortcut"),
        ):
            hl = AppKit.NSTextField.labelWithString_(col_title)
            hl.setFont_(AppKit.NSFont.systemFontOfSize_weight_(11.0, AppKit.NSFontWeightSemibold))
            hl.setTextColor_(AppKit.NSColor.secondaryLabelColor())
            hl.setFrame_(AppKit.NSMakeRect(col_x, hdr_y, col_w, 16.0))
            view.addSubview_(hl)

        count_lbl = AppKit.NSTextField.labelWithString_(f"{len(self.orb_items)} / {MAX_ORB_ITEMS}")
        count_lbl.setFont_(
            AppKit.NSFont.monospacedDigitSystemFontOfSize_weight_(11.5, AppKit.NSFontWeightMedium)
        )
        count_lbl.setTextColor_(AppKit.NSColor.secondaryLabelColor())
        count_lbl.setAlignment_(AppKit.NSTextAlignmentRight)
        count_lbl.setFrame_(AppKit.NSMakeRect(w - 28.0 - 60.0, hdr_y, 60.0, 16.0))
        view.addSubview_(count_lbl)
        self._orb_count_lbl = count_lbl

        card_w = w - 56.0
        card_h = hdr_y - 68.0
        card = self._card(view, 28.0, 62.0, card_w, card_h)

        scroll = AppKit.NSScrollView.alloc().initWithFrame_(
            AppKit.NSMakeRect(2.0, 2.0, card_w - 4.0, card_h - 4.0)
        )
        scroll.setHasVerticalScroller_(True)
        scroll.setDrawsBackground_(False)
        scroll.setBorderType_(AppKit.NSNoBorder)
        doc = _FlippedView.alloc().initWithFrame_(
            AppKit.NSMakeRect(0.0, 0.0, card_w - 20.0, card_h - 4.0)
        )
        scroll.setDocumentView_(doc)
        card.addSubview_(scroll)
        self._orb_scroll = scroll
        self._orb_doc = doc

        add_rm = AppKit.NSSegmentedControl.segmentedControlWithLabels_trackingMode_target_action_(
            ["+", "−"],
            AppKit.NSSegmentSwitchTrackingMomentary,
            self._target,
            "onOrbAddRemove:",
        )
        add_rm.setAccessibilityLabel_("Add or remove quick action slice")
        add_rm.setFrame_(AppKit.NSMakeRect(28.0, 20.0, 72.0, 26.0))
        add_rm.setEnabled_forSegment_(False, 1)
        view.addSubview_(add_rm)
        self._orb_add_rm = add_rm

        self._rebuild_orb_rows()

        reset_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Reset Defaults", self._target, "onResetOrb:"
        )
        reset_btn.setFrame_(AppKit.NSMakeRect(w - 28.0 - 125.0 - 133.0, 20.0, 125.0, 28.0))
        view.addSubview_(reset_btn)

        preview_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Preview Orb", self._target, "onPreviewOrb:"
        )
        preview_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
        preview_btn.setFrame_(AppKit.NSMakeRect(w - 28.0 - 125.0, 20.0, 125.0, 28.0))
        view.addSubview_(preview_btn)
        return view

    def _handle_orb_mode_changed(self) -> None:
        self._orb_selected_idx = None
        self._rebuild_orb_rows(reset_scroll=True)

    @staticmethod
    def _style_icon_button(btn: AppKit.NSButton, symbol_name: str) -> None:
        img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol_name, None)
        if img is not None:
            cfg = AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(
                15.0, AppKit.NSFontWeightMedium
            )
            styled = img.imageWithSymbolConfiguration_(cfg) if cfg is not None else img
            styled.setTemplate_(True)
            btn.setImage_(styled)

    def _rebuild_orb_rows(self, reset_scroll: bool = False) -> None:
        if self._orb_doc is None:
            return
        self._recorder.stop()

        saved_y = 0.0
        if self._orb_scroll is not None and not reset_scroll:
            saved_y = float(self._orb_scroll.contentView().bounds().origin.y)

        for sub in list(self._orb_doc.subviews()):
            sub.removeFromSuperview()
        self._orb_rows.clear()

        items = self._active_orb_list()[:MAX_ORB_ITEMS]
        if self._orb_selected_idx is not None and self._orb_selected_idx >= len(items):
            self._orb_selected_idx = None

        row_h = 38.0
        doc_w = float(self._orb_doc.frame().size.width)
        doc_h = max(320.0, len(items) * row_h + 12.0)
        self._orb_doc.setFrameSize_(AppKit.NSMakeSize(doc_w, doc_h))

        y = 6.0
        for idx, item in enumerate(items):
            is_selected = self._orb_selected_idx == idx
            num_btn = AppKit.NSButton.alloc().initWithFrame_(AppKit.NSMakeRect(6.0, y + 4.0, 26.0, 26.0))
            num_btn.setBordered_(False)
            num_btn.setWantsLayer_(True)
            num_btn.setTitle_(str(idx + 1))
            num_btn.setFont_(
                AppKit.NSFont.monospacedDigitSystemFontOfSize_weight_(12.0, AppKit.NSFontWeightMedium)
            )
            num_layer = num_btn.layer()
            if num_layer is not None:
                num_layer.setCornerRadius_(6.0)
                num_layer.setBackgroundColor_(
                    AppKit.NSColor.controlAccentColor().colorWithAlphaComponent_(0.16).CGColor()
                    if is_selected
                    else AppKit.NSColor.clearColor().CGColor()
                )
            num_btn.setContentTintColor_(
                AppKit.NSColor.controlAccentColor()
                if is_selected
                else AppKit.NSColor.secondaryLabelColor()
            )
            num_btn.setTag_(idx)
            num_btn.setTarget_(self._target)
            num_btn.setAction_("onSelectOrbRow:")
            num_btn.setAccessibilityLabel_(f"Select quick action {idx + 1}")
            self._orb_doc.addSubview_(num_btn)

            lbl_field = AppKit.NSTextField.alloc().initWithFrame_(
                AppKit.NSMakeRect(36.0, y + 6.0, 108.0, 22.0)
            )
            lbl_field.setStringValue_(item.label)
            lbl_field.setTarget_(self._target)
            lbl_field.setAction_("onOrbLabelChanged:")
            lbl_field.setAccessibilityLabel_(f"Quick action {idx + 1} label")
            self._orb_doc.addSubview_(lbl_field)

            icon_btn = AppKit.NSButton.alloc().initWithFrame_(
                AppKit.NSMakeRect(150.0, y + 5.0, 38.0, 24.0)
            )
            icon_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
            icon_btn.setTitle_("")
            self._style_icon_button(icon_btn, item.icon)
            icon_btn.setTag_(idx)
            icon_btn.setTarget_(self._target)
            icon_btn.setAction_("onOrbIconClick:")
            icon_btn.setAccessibilityLabel_(f"Choose icon for action {idx + 1}")
            self._orb_doc.addSubview_(icon_btn)

            action_popup = AppKit.NSPopUpButton.alloc().initWithFrame_pullsDown_(
                AppKit.NSMakeRect(194.0, y + 5.0, 162.0, 24.0), False
            )
            self._populate_action_popup(
                action_popup,
                self._target,
                action_sel="onOrbPopupChanged:",
                top_items=(
                    ("Open App…", ActionType.OPEN_APP),
                    ("Custom Shortcut…", ActionType.KEY_SHORTCUT),
                ),
                exclude_actions=frozenset(
                    {ActionType.QUICK_ORB_TOGGLE, ActionType.QUICK_KEY_ORB_TOGGLE}
                ),
            )
            action_popup.setTag_(idx)
            action_popup.setTarget_(self._target)
            action_popup.setAction_("onOrbPopupChanged:")
            action_popup.setAccessibilityLabel_(f"Action type for slice {idx + 1}")
            self._orb_doc.addSubview_(action_popup)

            target_btn = AppKit.NSButton.buttonWithTitle_target_action_(
                "", self._target, "onOrbTargetClick:"
            )
            target_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
            target_btn.setTag_(idx)
            target_btn.setFrame_(AppKit.NSMakeRect(362.0, y + 5.0, 146.0, 24.0))
            target_btn.setAccessibilityLabel_(f"Target for slice {idx + 1}")
            self._orb_doc.addSubview_(target_btn)

            if idx < len(items) - 1:
                div = AppKit.NSBox.alloc().initWithFrame_(
                    AppKit.NSMakeRect(12.0, y + row_h - 1.0, doc_w - 24.0, 1.0)
                )
                div.setBoxType_(AppKit.NSBoxSeparator)
                self._orb_doc.addSubview_(div)

            self._sync_orb_row_controls(action_popup, target_btn, item.action)
            self._orb_rows.append((lbl_field, icon_btn, action_popup, target_btn))
            y += row_h

        if self._orb_scroll is not None:
            clip = self._orb_scroll.contentView()
            clip_h = float(clip.bounds().size.height)
            max_y = max(0.0, doc_h - clip_h)
            clamped_y = max(0.0, min(max_y, saved_y))
            clip.scrollToPoint_(AppKit.NSMakePoint(0.0, clamped_y))
            self._orb_scroll.reflectScrolledClipView_(clip)

        if self._orb_count_lbl is not None:
            self._orb_count_lbl.setStringValue_(f"{len(items)} / {MAX_ORB_ITEMS}")
        if self._orb_add_rm is not None:
            self._orb_add_rm.setEnabled_forSegment_(len(items) < MAX_ORB_ITEMS, 0)
            can_remove = (
                len(items) > 2
                and self._orb_selected_idx is not None
                and 0 <= self._orb_selected_idx < len(items)
            )
            self._orb_add_rm.setEnabled_forSegment_(can_remove, 1)

    @staticmethod
    def _sync_orb_row_controls(
        action_popup: AppKit.NSPopUpButton, target_btn: AppKit.NSButton, act: InputAction
    ) -> None:
        target_item = SettingsWindow._find_menu_item_for_action(action_popup.menu(), act.action.name)
        if target_item is None:
            target_item = SettingsWindow._find_menu_item_for_action(
                action_popup.menu(), ActionType.KEY_SHORTCUT.name
            )
        if target_item is not None:
            if target_item.menu() == action_popup.menu():
                action_popup.selectItem_(target_item)
            else:
                action_popup.selectItem_(None)
                action_popup.setTitle_(target_item.title())
        if act.action == ActionType.OPEN_APP:
            target_btn.setHidden_(False)
            target_btn.setTitle_(act.app_name or "Choose App…")
        elif act.action == ActionType.KEY_SHORTCUT:
            target_btn.setHidden_(False)
            target_btn.setTitle_(
                format_shortcut_display(act.shortcut) if act.shortcut is not None else "Record…"
            )
        else:
            target_btn.setHidden_(True)

    def _open_orb_icon_grid(self, idx: int, anchor_btn: AppKit.NSButton) -> None:
        items = self._active_orb_list()
        if not (0 <= idx < len(items)):
            return

        def _on_pick(sym: str) -> None:
            item = items[idx]
            items[idx] = OrbItem(label=item.label, icon=sym, action=item.action)
            self._style_icon_button(anchor_btn, sym)
            self._commit_orb_changes()

        self._icon_popover.show_relative_to(anchor_btn, items[idx].icon, _on_pick)

    def _handle_orb_popup(self, sender) -> None:
        if isinstance(sender, AppKit.NSMenuItem):
            rep = sender.representedObject()
            if not (isinstance(rep, tuple) and len(rep) == 2):
                return
            action_popup, act_name = rep
            sel_title = str(sender.title())
        else:
            action_popup = sender
            sel_item = sender.selectedItem()
            if sel_item is None:
                return
            rep = sel_item.representedObject()
            if not (isinstance(rep, tuple) and len(rep) == 2):
                return
            _, act_name = rep
            sel_title = str(sel_item.title())

        idx = int(action_popup.tag())
        items = self._active_orb_list()
        if not (0 <= idx < len(items)):
            return
        try:
            act_type = ActionType[str(act_name)]
        except KeyError:
            return
        title = next((t for t, at in ASSIGNABLE_ACTIONS if at == act_type), sel_title)
        _, _, _, target_btn = self._orb_rows[idx]

        if act_type == ActionType.OPEN_APP:
            self._pick_app_via_finder(idx, target_btn)
        elif act_type == ActionType.KEY_SHORTCUT:
            target_btn.setHidden_(False)
            self._record_orb_shortcut(idx, target_btn)
        else:
            item = items[idx]
            new_act = InputAction(action=act_type, label=item.label or title)
            items[idx] = OrbItem(label=item.label, icon=item.icon, action=new_act)
            target_btn.setHidden_(True)
            action_popup.setTitle_(title)
            self._commit_orb_changes()

    def _handle_orb_target_click(self, idx: int, target_btn: AppKit.NSButton) -> None:
        items = self._active_orb_list()
        if not (0 <= idx < len(items)):
            return
        act_type = items[idx].action.action
        _, _, action_popup, _ = self._orb_rows[idx]
        sel_item = action_popup.selectedItem()
        if sel_item is not None and isinstance(sel_item.representedObject(), tuple):
            _, act_name = sel_item.representedObject()
            with contextlib.suppress(KeyError):
                act_type = ActionType[str(act_name)]
        if act_type == ActionType.OPEN_APP:
            self._pick_app_via_finder(idx, target_btn)
        elif act_type == ActionType.KEY_SHORTCUT:
            self._record_orb_shortcut(idx, target_btn)

    def _pick_app_via_finder(self, idx: int, target_btn: AppKit.NSButton) -> None:
        items = self._active_orb_list()
        panel = AppKit.NSOpenPanel.openPanel()
        panel.setTitle_("Choose Application")
        panel.setCanChooseFiles_(True)
        panel.setCanChooseDirectories_(False)
        panel.setAllowsMultipleSelection_(False)
        panel.setAllowedFileTypes_(["app"])
        panel.setDirectoryURL_(Foundation.NSURL.fileURLWithPath_("/Applications"))
        if panel.runModal() == AppKit.NSModalResponseOK and panel.URL() is not None:
            app_name = Foundation.NSFileManager.defaultManager().displayNameAtPath_(
                panel.URL().path()
            ).removesuffix(".app")
            item = items[idx]
            new_label = item.label if item.label != "New Action" else app_name
            items[idx] = OrbItem(
                label=new_label, icon=item.icon, action=open_app(app_name, label=new_label)
            )
            lbl_field = self._orb_rows[idx][0]
            lbl_field.setStringValue_(new_label)
            target_btn.setHidden_(False)
            target_btn.setTitle_(app_name)
            self._commit_orb_changes()
        else:
            _, _, action_popup, _ = self._orb_rows[idx]
            self._sync_orb_row_controls(action_popup, target_btn, items[idx].action)

    def _record_orb_shortcut(self, idx: int, target_btn: AppKit.NSButton) -> None:
        items = self._active_orb_list()

        def _on_done(spec: ShortcutSpec) -> None:
            item = items[idx]
            new_act = InputAction(
                action=ActionType.KEY_SHORTCUT, shortcut=spec, label=item.label or spec.label
            )
            items[idx] = OrbItem(label=item.label, icon=item.icon, action=new_act)
            self._commit_orb_changes()

        self._recorder.start(target_btn, _on_done)

    def _commit_orb_changes(self) -> None:
        items = self._active_orb_list()
        for idx, (lbl_field, _, _, _) in enumerate(self._orb_rows):
            if idx < len(items):
                lbl = str(lbl_field.stringValue()).strip() or f"Action {idx + 1}"
                it = items[idx]
                items[idx] = OrbItem(label=lbl, icon=it.icon, action=it.action)
        if self._is_quick_key_mode():
            if self._on_quick_key_updated is not None:
                self._on_quick_key_updated(items)
        elif self._on_orb_updated is not None:
            self._on_orb_updated(items)
        self._notify_and_save()

    def _select_orb_row(self, idx: int) -> None:
        items = self._active_orb_list()
        if 0 <= idx < len(items):
            self._orb_selected_idx = idx
            self._rebuild_orb_rows()

    def _add_orb_row(self) -> None:
        items = self._active_orb_list()
        if len(items) >= MAX_ORB_ITEMS:
            return
        self._commit_orb_changes()
        items.append(OrbItem("New Action", "star", open_app("Finder", label="Finder")))
        self._orb_selected_idx = len(items) - 1
        self._rebuild_orb_rows()
        self._commit_orb_changes()

    def _remove_selected_orb_row(self) -> None:
        items = self._active_orb_list()
        idx = self._orb_selected_idx
        if idx is None or len(items) <= 2 or not (0 <= idx < len(items)):
            return
        self._commit_orb_changes()
        items.pop(idx)
        self._orb_selected_idx = None
        self._rebuild_orb_rows()
        self._commit_orb_changes()

    def _reset_orb_defaults(self) -> None:
        self._orb_selected_idx = None
        if self._is_quick_key_mode():
            self.quick_key_items[:] = default_quick_key_items()
        else:
            self.orb_items[:] = default_orb_items()
        self._rebuild_orb_rows(reset_scroll=True)
        self._commit_orb_changes()
