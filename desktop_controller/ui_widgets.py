"""Reusable native macOS widgets: SF Symbol Grid Popover and Key-Capture Shortcut Recorder."""

from __future__ import annotations

from collections.abc import Callable

import AppKit
import Foundation
import objc
import Quartz

from desktop_controller.bindings import ORB_ICON_CATALOG, format_chord_name, format_shortcut_display
from desktop_controller.types import Button, ShortcutSpec


class _IconPickTarget(Foundation.NSObject):
    def initWithCallback_(self, cb: Callable[[str], None]):
        self = objc.super(_IconPickTarget, self).init()
        if self is None:
            return None
        self.cb = cb
        return self

    @objc.IBAction
    def onPick_(self, sender) -> None:
        sym = str(sender.representedObject() or "star")
        self.cb(sym)


class IconGridPopover:
    """Transient NSPopover displaying a 6x5 grid of flat macOS SF Symbols."""

    _COLS = 6
    _CELL = 38.0
    _GAP = 6.0
    _PAD = 12.0

    def __init__(self) -> None:
        self._popover = AppKit.NSPopover.alloc().init()
        self._popover.setBehavior_(AppKit.NSPopoverBehaviorTransient)
        self._on_pick: Callable[[str], None] | None = None
        self._target = _IconPickTarget.alloc().initWithCallback_(self._handle_pick)
        self._buttons: list[tuple[str, AppKit.NSButton]] = []

        rows = (len(ORB_ICON_CATALOG) + self._COLS - 1) // self._COLS
        w = self._PAD * 2 + self._COLS * self._CELL + (self._COLS - 1) * self._GAP
        h = self._PAD * 2 + rows * self._CELL + (rows - 1) * self._GAP + 22.0

        vc = AppKit.NSViewController.alloc().init()
        root = AppKit.NSView.alloc().initWithFrame_(AppKit.NSMakeRect(0.0, 0.0, w, h))

        title = AppKit.NSTextField.labelWithString_("Choose Icon")
        title.setFont_(AppKit.NSFont.systemFontOfSize_weight_(11.5, AppKit.NSFontWeightSemibold))
        title.setTextColor_(AppKit.NSColor.secondaryLabelColor())
        title.setFrame_(AppKit.NSMakeRect(self._PAD, h - 24.0, w - self._PAD * 2, 16.0))
        root.addSubview_(title)

        for idx, (friendly, sym_name) in enumerate(ORB_ICON_CATALOG):
            col = idx % self._COLS
            row = idx // self._COLS
            x = self._PAD + col * (self._CELL + self._GAP)
            y = h - 30.0 - (row + 1) * self._CELL - row * self._GAP

            btn = AppKit.NSButton.alloc().initWithFrame_(AppKit.NSMakeRect(x, y, self._CELL, self._CELL))
            btn.setBordered_(False)
            btn.setWantsLayer_(True)
            layer = btn.layer()
            if layer is not None:
                layer.setCornerRadius_(7.0)
            btn.setTitle_("")
            img = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(sym_name, friendly)
            if img is not None:
                cfg = AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(
                    16.0, AppKit.NSFontWeightMedium
                )
                styled = img.imageWithSymbolConfiguration_(cfg) if cfg is not None else img
                styled.setTemplate_(True)
                btn.setImage_(styled)
            btn.setRepresentedObject_(sym_name)
            btn.setToolTip_(friendly)
            btn.setAccessibilityLabel_(friendly)
            btn.setTarget_(self._target)
            btn.setAction_("onPick:")
            root.addSubview_(btn)
            self._buttons.append((sym_name, btn))

        vc.setView_(root)
        self._popover.setContentViewController_(vc)

    def _handle_pick(self, symbol_name: str) -> None:
        self._popover.close()
        if self._on_pick is not None:
            self._on_pick(symbol_name)

    def show_relative_to(
        self, anchor_view: AppKit.NSView, current_symbol: str, on_pick: Callable[[str], None]
    ) -> None:
        self._on_pick = on_pick
        for sym, btn in self._buttons:
            selected = sym == current_symbol
            layer = btn.layer()
            if layer is not None:
                color = (
                    AppKit.NSColor.controlAccentColor().colorWithAlphaComponent_(0.22)
                    if selected
                    else AppKit.NSColor.clearColor()
                )
                layer.setBackgroundColor_(color.CGColor())
            btn.setContentTintColor_(
                AppKit.NSColor.controlAccentColor() if selected else AppKit.NSColor.labelColor()
            )
        self._popover.showRelativeToRect_ofView_preferredEdge_(
            anchor_view.bounds(), anchor_view, AppKit.NSMinYEdge
        )


def _mods_from_nsevent_flags(flags: int) -> tuple[str, ...]:
    mods: list[str] = []
    if flags & AppKit.NSEventModifierFlagControl:
        mods.append("ctrl")
    if flags & AppKit.NSEventModifierFlagOption:
        mods.append("alt")
    if flags & AppKit.NSEventModifierFlagShift:
        mods.append("shift")
    if flags & AppKit.NSEventModifierFlagCommand:
        mods.append("cmd")
    return tuple(mods)


def extract_shortcut_from_nsevent(event: AppKit.NSEvent) -> ShortcutSpec | None:
    """Convert an NSEvent keyDown into a ShortcutSpec, or None if Escape/cancelled."""
    keycode = int(event.keyCode())
    mods = _mods_from_nsevent_flags(int(event.modifierFlags()))

    # Plain Escape cancels recording
    if keycode == 53 and not mods:
        return None

    spec = ShortcutSpec(keycode=keycode, modifiers=mods)
    return ShortcutSpec(
        keycode=keycode,
        modifiers=mods,
        label=format_shortcut_display(spec),
    )


def extract_mouse_shortcut_from_nsevent(event: AppKit.NSEvent) -> ShortcutSpec | None:
    """Convert an NSEvent mouseDown into a ShortcutSpec with optional modifiers."""
    ev_type = event.type()
    if ev_type == AppKit.NSEventTypeLeftMouseDown:
        mouse_btn = "left"
    elif ev_type == AppKit.NSEventTypeRightMouseDown:
        mouse_btn = "right"
    elif ev_type == AppKit.NSEventTypeOtherMouseDown:
        mouse_btn = "middle" if int(event.buttonNumber()) == 2 else ""
    else:
        mouse_btn = ""
    if not mouse_btn:
        return None
    mods = _mods_from_nsevent_flags(int(event.modifierFlags()))
    spec = ShortcutSpec(keycode=-1, modifiers=mods, mouse_button=mouse_btn)
    return ShortcutSpec(
        keycode=-1,
        modifiers=mods,
        mouse_button=mouse_btn,
        label=format_shortcut_display(spec),
    )


def extract_shortcut_from_cgevent(event) -> ShortcutSpec | None:
    """Convert a Quartz CGEvent keyDown into a ShortcutSpec, or None if Escape/cancelled."""
    keycode = int(Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode))
    flags = int(Quartz.CGEventGetFlags(event))
    mods: list[str] = []
    if flags & Quartz.kCGEventFlagMaskControl:
        mods.append("ctrl")
    if flags & Quartz.kCGEventFlagMaskAlternate:
        mods.append("alt")
    if flags & Quartz.kCGEventFlagMaskShift:
        mods.append("shift")
    if flags & Quartz.kCGEventFlagMaskCommand:
        mods.append("cmd")

    if keycode == 53 and not mods:
        return None

    spec = ShortcutSpec(keycode=keycode, modifiers=tuple(mods))
    return ShortcutSpec(
        keycode=keycode,
        modifiers=tuple(mods),
        label=format_shortcut_display(spec),
    )


class _ShortcutPopoverDelegate(Foundation.NSObject):
    def initWithOwner_(self, owner: ShortcutRecorderController):
        self = objc.super(_ShortcutPopoverDelegate, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    def popoverDidClose_(self, _notification) -> None:
        self.owner._on_popover_closed()

    @objc.IBAction
    def onCancel_(self, _sender) -> None:
        self.owner.stop()


class ShortcutRecorderController:
    """Captures keyboard shortcuts and mouse clicks in a capture popover."""

    _POP_W = 264.0
    _POP_H = 148.0

    def __init__(self) -> None:
        self._monitor = None
        self._mouse_monitor = None
        self._tap = None
        self._tap_source = None
        self._active_btn: AppKit.NSButton | None = None
        self._prev_title = ""
        self._popover: AppKit.NSPopover | None = None
        self._delegate = _ShortcutPopoverDelegate.alloc().initWithOwner_(self)
        self._capture_box: AppKit.NSBox | None = None
        self._closing_popover = False

    def _on_popover_closed(self) -> None:
        if not self._closing_popover:
            self.stop()

    def stop(self) -> None:
        """Cancel any active capture, close the capture popover, and restore the button title."""
        if self._tap is not None:
            Quartz.CGEventTapEnable(self._tap, False)
            if self._tap_source is not None:
                Quartz.CFRunLoopRemoveSource(
                    Quartz.CFRunLoopGetMain(),
                    self._tap_source,
                    Quartz.kCFRunLoopCommonModes,
                )
            Quartz.CFMachPortInvalidate(self._tap)
            self._tap = None
            self._tap_source = None
        if self._monitor is not None:
            AppKit.NSEvent.removeMonitor_(self._monitor)
            self._monitor = None
        if self._mouse_monitor is not None:
            AppKit.NSEvent.removeMonitor_(self._mouse_monitor)
            self._mouse_monitor = None
        if self._popover is not None and self._popover.isShown():
            self._closing_popover = True
            self._popover.performClose_(None)
            self._closing_popover = False
        self._capture_box = None
        if self._active_btn is not None:
            self._active_btn.setTitle_(self._prev_title)
            self._active_btn.setContentTintColor_(None)
            self._active_btn = None

    def _finish(self, spec: ShortcutSpec | None, on_recorded: Callable[[ShortcutSpec], None]) -> None:
        btn = self._active_btn
        prev = self._prev_title
        self._active_btn = None
        self.stop()
        if btn is not None:
            btn.setContentTintColor_(None)
            if spec is None:
                btn.setTitle_(prev)
            else:
                btn.setTitle_(format_shortcut_display(spec))
                on_recorded(spec)

    def _show_capture_popover(self, anchor: AppKit.NSButton) -> AppKit.NSBox:
        pop = AppKit.NSPopover.alloc().init()
        pop.setBehavior_(AppKit.NSPopoverBehaviorTransient)
        pop.setDelegate_(self._delegate)

        vc = AppKit.NSViewController.alloc().init()
        root = AppKit.NSView.alloc().initWithFrame_(
            AppKit.NSMakeRect(0.0, 0.0, self._POP_W, self._POP_H)
        )

        title = AppKit.NSTextField.labelWithString_("Record Shortcut or Mouse Click")
        title.setFont_(AppKit.NSFont.systemFontOfSize_weight_(12.0, AppKit.NSFontWeightSemibold))
        title.setAlignment_(AppKit.NSTextAlignmentCenter)
        title.setFrame_(AppKit.NSMakeRect(12.0, self._POP_H - 26.0, self._POP_W - 24.0, 18.0))
        root.addSubview_(title)

        box = AppKit.NSBox.alloc().initWithFrame_(
            AppKit.NSMakeRect(14.0, 38.0, self._POP_W - 28.0, 74.0)
        )
        box.setBoxType_(AppKit.NSBoxCustom)
        box.setCornerRadius_(8.0)
        box.setBorderWidth_(1.5)
        box.setBorderColor_(AppKit.NSColor.controlAccentColor())
        box.setFillColor_(AppKit.NSColor.controlAccentColor().colorWithAlphaComponent_(0.08))
        box.setContentViewMargins_(AppKit.NSMakeSize(0.0, 0.0))

        prompt = AppKit.NSTextField.wrappingLabelWithString_(
            "Press any key combination\nor click mouse here\n(Left · Right · Middle)"
        )
        prompt.setFont_(AppKit.NSFont.systemFontOfSize_(11.5))
        prompt.setTextColor_(AppKit.NSColor.labelColor())
        prompt.setAlignment_(AppKit.NSTextAlignmentCenter)
        prompt.setFrame_(AppKit.NSMakeRect(8.0, 11.0, self._POP_W - 44.0, 52.0))
        box.addSubview_(prompt)
        root.addSubview_(box)

        hint = AppKit.NSTextField.labelWithString_("Esc to cancel")
        hint.setFont_(AppKit.NSFont.systemFontOfSize_(10.5))
        hint.setTextColor_(AppKit.NSColor.secondaryLabelColor())
        hint.setFrame_(AppKit.NSMakeRect(14.0, 11.0, 120.0, 16.0))
        root.addSubview_(hint)

        cancel_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Cancel", self._delegate, "onCancel:"
        )
        cancel_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
        cancel_btn.setControlSize_(AppKit.NSControlSizeSmall)
        cancel_btn.setFrame_(AppKit.NSMakeRect(self._POP_W - 78.0, 8.0, 64.0, 22.0))
        root.addSubview_(cancel_btn)

        vc.setView_(root)
        pop.setContentViewController_(vc)
        pop.setContentSize_(AppKit.NSMakeSize(self._POP_W, self._POP_H))
        pop.showRelativeToRect_ofView_preferredEdge_(anchor.bounds(), anchor, AppKit.NSMinYEdge)
        self._popover = pop
        self._capture_box = box
        return box

    def start(
        self, button: AppKit.NSButton, on_recorded: Callable[[ShortcutSpec], None]
    ) -> None:
        """Open the capture popup and record the next key combo or mouse click."""
        self.stop()
        self._active_btn = button
        self._prev_title = str(button.title())
        button.setTitle_("Recording…")
        button.setContentTintColor_(AppKit.NSColor.controlAccentColor())

        self._show_capture_popover(button)

        def _mouse_handler(ev: AppKit.NSEvent):
            box = self._capture_box
            if box is None or ev.window() != box.window():
                return ev
            pt = box.convertPoint_fromView_(ev.locationInWindow(), None)
            if not AppKit.NSPointInRect(pt, box.bounds()):
                return ev
            spec = extract_mouse_shortcut_from_nsevent(ev)
            if spec is not None:
                self._finish(spec, on_recorded)
                return None
            return ev

        mouse_mask = (
            AppKit.NSEventMaskLeftMouseDown
            | AppKit.NSEventMaskRightMouseDown
            | AppKit.NSEventMaskOtherMouseDown
        )
        self._mouse_monitor = AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
            mouse_mask, _mouse_handler
        )

        def _tap_cb(proxy, etype, event, refcon):
            if etype == Quartz.kCGEventTapDisabledByTimeout and self._tap is not None:
                Quartz.CGEventTapEnable(self._tap, True)
                return event
            if etype != Quartz.kCGEventKeyDown:
                return event
            spec = extract_shortcut_from_cgevent(event)
            self._finish(spec, on_recorded)
            return None  # consume event before macOS system shortcuts fire

        tap = Quartz.CGEventTapCreate(
            Quartz.kCGHIDEventTap,
            Quartz.kCGHeadInsertEventTap,
            Quartz.kCGEventTapOptionDefault,
            Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown),
            _tap_cb,
            None,
        )
        if tap is not None:
            src = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
            Quartz.CFRunLoopAddSource(
                Quartz.CFRunLoopGetMain(), src, Quartz.kCFRunLoopCommonModes
            )
            Quartz.CGEventTapEnable(tap, True)
            self._tap = tap
            self._tap_source = src
            return

        # Fallback if Accessibility CGEventTap is unavailable
        def _ns_handler(ev: AppKit.NSEvent):
            spec = extract_shortcut_from_nsevent(ev)
            self._finish(spec, on_recorded)
            return None

        self._monitor = AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
            AppKit.NSEventMaskKeyDown, _ns_handler
        )


_CONTROLLER_HOTSPOTS: list[tuple[Button, str, float, float, float, float, bool]] = [
    # (Button, label, x, y, w, h, is_circle) — AppKit coords inside 316x176 canvas
    (Button.ZL, "ZL", 38.0, 146.0, 44.0, 18.0, False),
    (Button.L, "L", 38.0, 124.0, 44.0, 18.0, False),
    (Button.R, "R", 234.0, 124.0, 44.0, 18.0, False),
    (Button.ZR, "ZR", 234.0, 146.0, 44.0, 18.0, False),
    (Button.L3, "L3", 58.0, 82.0, 34.0, 34.0, True),
    (Button.DPAD_UP, "↑", 102.0, 64.0, 18.0, 18.0, False),
    (Button.DPAD_DOWN, "↓", 102.0, 30.0, 18.0, 18.0, False),
    (Button.DPAD_LEFT, "←", 84.0, 47.0, 18.0, 18.0, False),
    (Button.DPAD_RIGHT, "→", 120.0, 47.0, 18.0, 18.0, False),
    (Button.MINUS, "−", 122.0, 102.0, 18.0, 18.0, True),
    (Button.CAPTURE, "◎", 124.0, 82.0, 20.0, 20.0, False),
    (Button.HOME, "⌂", 172.0, 82.0, 20.0, 20.0, True),
    (Button.PLUS, "+", 176.0, 102.0, 18.0, 18.0, True),
    (Button.R3, "R3", 184.0, 38.0, 34.0, 34.0, True),
    (Button.X, "X", 236.0, 100.0, 22.0, 22.0, True),
    (Button.Y, "Y", 214.0, 80.0, 22.0, 22.0, True),
    (Button.A, "A", 258.0, 80.0, 22.0, 22.0, True),
    (Button.B, "B", 236.0, 60.0, 22.0, 22.0, True),
]


class _ControllerMapTarget(Foundation.NSObject):
    def initWithOwner_(self, owner: ControllerMapPopover):
        self = objc.super(_ControllerMapTarget, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    @objc.IBAction
    def onToggleButton_(self, sender) -> None:
        self.owner._toggle_button_tag(int(sender.tag()))

    @objc.IBAction
    def onClear_(self, sender) -> None:
        self.owner._clear_selection()

    @objc.IBAction
    def onCommit_(self, sender) -> None:
        self.owner._commit()


class _ControllerBodyView(AppKit.NSView):
    """Draws a clean vector controller silhouette behind interactive button hotspots."""

    def drawRect_(self, dirty_rect) -> None:
        b = self.bounds()
        w, h = float(b.size.width), float(b.size.height)
        body = AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            AppKit.NSMakeRect(26.0, 22.0, w - 52.0, h - 54.0), 28.0, 28.0
        )
        AppKit.NSColor.controlBackgroundColor().setFill()
        body.fill()
        AppKit.NSColor.separatorColor().setStroke()
        body.setLineWidth_(1.2)
        body.stroke()


class ControllerMapPopover:
    """Interactive controller diagram popover for building custom button combos."""

    _W = 340.0
    _H = 258.0

    def __init__(self) -> None:
        self._popover = AppKit.NSPopover.alloc().init()
        self._popover.setBehavior_(AppKit.NSPopoverBehaviorTransient)
        self._target = _ControllerMapTarget.alloc().initWithOwner_(self)
        self._selected: set[Button] = set()
        self._live_btns: frozenset[Button] = frozenset()
        self._on_commit: Callable[[frozenset[Button]], None] | None = None
        self._btn_views: dict[Button, AppKit.NSButton] = {}
        self._combo_lbl: AppKit.NSTextField | None = None
        self._add_btn: AppKit.NSButton | None = None
        self._is_open = False

    @property
    def is_open(self) -> bool:
        return self._is_open or bool(self._popover.isShown())

    def close(self) -> None:
        self._is_open = False
        if self._popover.isShown():
            self._popover.performClose_(None)

    def _toggle_button_tag(self, tag: int) -> None:
        btn = next((b for b, *_ in _CONTROLLER_HOTSPOTS if b.value == tag), None)
        if btn is None:
            return
        if btn in self._selected:
            self._selected.remove(btn)
        else:
            self._selected.add(btn)
        self._refresh_ui()

    def _clear_selection(self) -> None:
        self._selected.clear()
        self._refresh_ui()

    def _commit(self) -> None:
        if not self._selected or self._on_commit is None:
            return
        combo = frozenset(self._selected)
        cb = self._on_commit
        self.close()
        cb(combo)

    def feed_buttons(self, btns: frozenset[Button]) -> None:
        """Highlight live controller presses on the diagram and capture combinations."""
        if not self.is_open:
            return
        self._live_btns = btns
        if btns:
            self._selected.update(btns)
        self._refresh_ui()

    def _refresh_ui(self) -> None:
        active = self._selected | self._live_btns
        for btn, view in self._btn_views.items():
            is_on = btn in active
            layer = view.layer()
            if layer is not None:
                layer.setBackgroundColor_(
                    AppKit.NSColor.controlAccentColor().CGColor()
                    if is_on
                    else AppKit.NSColor.quaternaryLabelColor().CGColor()
                )
            view.setContentTintColor_(
                AppKit.NSColor.whiteColor() if is_on else AppKit.NSColor.labelColor()
            )
        if self._combo_lbl is not None:
            txt = format_chord_name(frozenset(self._selected)) if self._selected else "Select buttons…"
            self._combo_lbl.setStringValue_(txt)
        if self._add_btn is not None:
            self._add_btn.setEnabled_(bool(self._selected))

    def show_relative_to(
        self,
        anchor: AppKit.NSView,
        on_commit: Callable[[frozenset[Button]], None],
    ) -> None:
        """Open the interactive controller map anchored to `anchor`."""
        self._selected.clear()
        self._live_btns = frozenset()
        self._on_commit = on_commit
        self._btn_views.clear()

        vc = AppKit.NSViewController.alloc().init()
        root = AppKit.NSView.alloc().initWithFrame_(AppKit.NSMakeRect(0.0, 0.0, self._W, self._H))

        hint = AppKit.NSTextField.labelWithString_("Press on controller or click buttons below")
        hint.setFont_(AppKit.NSFont.systemFontOfSize_(11.5))
        hint.setTextColor_(AppKit.NSColor.secondaryLabelColor())
        hint.setAlignment_(AppKit.NSTextAlignmentCenter)
        hint.setFrame_(AppKit.NSMakeRect(12.0, self._H - 28.0, self._W - 24.0, 18.0))
        root.addSubview_(hint)

        canvas = _ControllerBodyView.alloc().initWithFrame_(
            AppKit.NSMakeRect(12.0, 48.0, 316.0, 176.0)
        )
        for btn, label, x, y, bw, bh, is_circle in _CONTROLLER_HOTSPOTS:
            b = AppKit.NSButton.alloc().initWithFrame_(AppKit.NSMakeRect(x, y, bw, bh))
            b.setBordered_(False)
            b.setWantsLayer_(True)
            b.setTitle_(label)
            b.setFont_(AppKit.NSFont.systemFontOfSize_weight_(10.5, AppKit.NSFontWeightSemibold))
            layer = b.layer()
            if layer is not None:
                layer.setCornerRadius_(bh * 0.5 if is_circle else 5.0)
            b.setTag_(btn.value)
            b.setTarget_(self._target)
            b.setAction_("onToggleButton:")
            b.setAccessibilityLabel_(f"Toggle {btn.name}")
            canvas.addSubview_(b)
            self._btn_views[btn] = b
        root.addSubview_(canvas)

        combo_lbl = AppKit.NSTextField.labelWithString_("Select buttons…")
        combo_lbl.setFont_(AppKit.NSFont.systemFontOfSize_weight_(12.5, AppKit.NSFontWeightSemibold))
        combo_lbl.setFrame_(AppKit.NSMakeRect(14.0, 15.0, 155.0, 20.0))
        root.addSubview_(combo_lbl)
        self._combo_lbl = combo_lbl

        clr_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Clear", self._target, "onClear:"
        )
        clr_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
        clr_btn.setControlSize_(AppKit.NSControlSizeSmall)
        clr_btn.setAccessibilityLabel_("Clear selected buttons")
        clr_btn.setFrame_(AppKit.NSMakeRect(self._W - 14.0 - 94.0 - 62.0, 12.0, 56.0, 24.0))
        root.addSubview_(clr_btn)

        add_btn = AppKit.NSButton.buttonWithTitle_target_action_(
            "Add Combo", self._target, "onCommit:"
        )
        add_btn.setBezelStyle_(AppKit.NSBezelStyleRounded)
        add_btn.setKeyEquivalent_("\r")
        add_btn.setControlSize_(AppKit.NSControlSizeSmall)
        add_btn.setAccessibilityLabel_("Add selected button combination")
        add_btn.setFrame_(AppKit.NSMakeRect(self._W - 14.0 - 94.0, 12.0, 94.0, 24.0))
        root.addSubview_(add_btn)
        self._add_btn = add_btn

        self._refresh_ui()
        vc.setView_(root)
        self._popover.setContentViewController_(vc)
        self._popover.setContentSize_(AppKit.NSMakeSize(self._W, self._H))
        self._is_open = True
        self._popover.showRelativeToRect_ofView_preferredEdge_(
            anchor.bounds(), anchor, AppKit.NSRectEdgeMaxY
        )
