"""Native macOS Liquid Glass Quick-Action Radial Orb (+ Menu button)."""

from __future__ import annotations

import math

import AppKit
import Foundation
import objc

from desktop_controller.bindings import OrbItem
from desktop_controller.macos_input import active_display_frame

_ORB_TINTS: dict[str, tuple[float, float, float, float] | None] = {
    "clear": None,
    "blue": (0.18, 0.48, 0.95, 0.16),
    "indigo": (0.38, 0.32, 0.92, 0.16),
    "teal": (0.14, 0.68, 0.72, 0.16),
    "rose": (0.90, 0.28, 0.48, 0.16),
    "amber": (0.92, 0.58, 0.14, 0.16),
    "graphite": (0.12, 0.14, 0.18, 0.22),
}


def angle_to_slice_index(
    x: float, y: float, count: int = 8, deadzone: float = 0.28
) -> int | None:
    """Map stick (x, y) (+Y up) to clockwise slice index 0..count-1 starting at 12 o'clock."""
    if count <= 0 or math.hypot(x, y) < deadzone:
        return None
    angle_deg = math.degrees(math.atan2(x, y)) % 360.0
    step = 360.0 / float(count)
    return int(((angle_deg + step * 0.5) % 360.0) // step) % count


def _draw_sf_symbol(
    symbol_name: str, cx: float, cy: float, point_size: float, alpha: float
) -> None:
    """Draw a crisp SF Symbol centered at (cx, cy) with subtle contrast shadow."""
    base = AppKit.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol_name, None)
    if base is None:
        return
    size_cfg = AppKit.NSImageSymbolConfiguration.configurationWithPointSize_weight_(
        point_size, AppKit.NSFontWeightMedium
    )
    color = AppKit.NSColor.colorWithCalibratedWhite_alpha_(1.0, alpha)
    color_cfg = AppKit.NSImageSymbolConfiguration.configurationWithHierarchicalColor_(color)
    cfg = size_cfg.configurationByApplyingConfiguration_(color_cfg)
    img = base.imageWithSymbolConfiguration_(cfg) if cfg is not None else base
    sz = img.size()
    rect = AppKit.NSMakeRect(cx - sz.width * 0.5, cy - sz.height * 0.5, sz.width, sz.height)

    ctx = AppKit.NSGraphicsContext.currentContext()
    if ctx is not None:
        ctx.saveGraphicsState()
        shadow = AppKit.NSShadow.alloc().init()
        shadow.setShadowOffset_(AppKit.NSMakeSize(0.0, -1.0))
        shadow.setShadowBlurRadius_(3.5)
        shadow.setShadowColor_(AppKit.NSColor.colorWithCalibratedWhite_alpha_(0.0, 0.55))
        shadow.set()
        img.drawInRect_fromRect_operation_fraction_(
            rect, AppKit.NSZeroRect, AppKit.NSCompositingOperationSourceOver, 1.0
        )
        ctx.restoreGraphicsState()
    else:
        img.drawInRect_fromRect_operation_fraction_(
            rect, AppKit.NSZeroRect, AppKit.NSCompositingOperationSourceOver, 1.0
        )


class _OrbCanvasView(AppKit.NSView):
    """Draws radial slices, specular glass highlights, SF Symbols, and labels."""

    def initWithFrame_items_(self, frame, items: list[OrbItem]):
        self = objc.super(_OrbCanvasView, self).initWithFrame_(frame)
        if self is None:
            return None
        self._items = items
        self._selected_index: int | None = None
        self._mode_label = "Quick Action"
        return self

    def setSelectedIndex_(self, index: int | None) -> None:
        if index != self._selected_index:
            self._selected_index = index
            self.setNeedsDisplay_(True)

    def drawRect_(self, dirty_rect) -> None:
        bounds = self.bounds()
        w = float(bounds.size.width)
        h = float(bounds.size.height)
        cx, cy = w * 0.5, h * 0.5
        outer_r = min(w, h) * 0.5 - 3.0
        inner_r = 56.0
        n = max(1, len(self._items))
        step_deg = 360.0 / float(n)

        text_shadow = AppKit.NSShadow.alloc().init()
        text_shadow.setShadowOffset_(AppKit.NSMakeSize(0.0, -1.0))
        text_shadow.setShadowBlurRadius_(4.0)
        text_shadow.setShadowColor_(AppKit.NSColor.colorWithCalibratedWhite_alpha_(0.0, 0.75))

        # Subtle dark-glass scrim so white icons & labels remain legible over bright windows
        orb_circle = AppKit.NSBezierPath.bezierPathWithOvalInRect_(
            AppKit.NSMakeRect(cx - outer_r, cy - outer_r, outer_r * 2.0, outer_r * 2.0)
        )
        scrim_grad = AppKit.NSGradient.alloc().initWithStartingColor_endingColor_(
            AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.09, 0.11, 0.18, 0.52),
            AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.06, 0.08, 0.14, 0.40),
        )
        scrim_grad.drawInBezierPath_relativeCenterPosition_(orb_circle, AppKit.NSZeroPoint)

        # Radial slices over Liquid Glass
        for idx, item in enumerate(self._items):
            center_appkit_deg = 90.0 - idx * step_deg
            start_deg = center_appkit_deg - step_deg * 0.5
            end_deg = center_appkit_deg + step_deg * 0.5
            is_sel = idx == self._selected_index

            wedge = AppKit.NSBezierPath.bezierPath()
            wedge.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
                AppKit.NSMakePoint(cx, cy), outer_r - 1.5, start_deg, end_deg, False
            )
            wedge.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
                AppKit.NSMakePoint(cx, cy), inner_r + 2.0, end_deg, start_deg, True
            )
            wedge.closePath()

            if is_sel:
                sel_grad = AppKit.NSGradient.alloc().initWithColors_(
                    [
                        AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.18, 0.56, 1.0, 0.58),
                        AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.38, 0.76, 1.0, 0.34),
                    ]
                )
                sel_grad.drawInBezierPath_angle_(wedge, center_appkit_deg)
                AppKit.NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.85).setStroke()
                wedge.setLineWidth_(1.6)
                wedge.stroke()
            else:
                # Subtle hairline divider only
                rad = math.radians(start_deg)
                line = AppKit.NSBezierPath.bezierPath()
                line.moveToPoint_(
                    AppKit.NSMakePoint(cx + (inner_r + 2.0) * math.cos(rad), cy + (inner_r + 2.0) * math.sin(rad))
                )
                line.lineToPoint_(
                    AppKit.NSMakePoint(cx + (outer_r - 2.0) * math.cos(rad), cy + (outer_r - 2.0) * math.sin(rad))
                )
                AppKit.NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.22).setStroke()
                line.setLineWidth_(0.75)
                line.stroke()

            mid_rad = math.radians(center_appkit_deg)
            label_r = (inner_r + outer_r) * (0.58 if n > 8 else 0.54)
            lx = cx + label_r * math.cos(mid_rad)
            ly = cy + label_r * math.sin(mid_rad)

            icon_pt = 15.5 if n > 9 else 19.0
            lbl_pt = 9.5 if n > 9 else 11.0
            _draw_sf_symbol(item.icon, lx, ly + 8.0, icon_pt, 1.0 if is_sel else 0.94)

            lbl_attrs = {
                AppKit.NSFontAttributeName: AppKit.NSFont.systemFontOfSize_weight_(
                    lbl_pt, AppKit.NSFontWeightSemibold if is_sel else AppKit.NSFontWeightMedium
                ),
                AppKit.NSForegroundColorAttributeName: AppKit.NSColor.colorWithCalibratedWhite_alpha_(
                    1.0, 1.0 if is_sel else 0.94
                ),
                AppKit.NSShadowAttributeName: text_shadow,
            }
            lbl_str = Foundation.NSString.stringWithString_(item.label)
            lsz = lbl_str.sizeWithAttributes_(lbl_attrs)
            lbl_str.drawAtPoint_withAttributes_(
                AppKit.NSMakePoint(lx - lsz.width * 0.5, ly - 18.0), lbl_attrs
            )

        # Specular glass catchlight arcs on outer edge & hub edge
        top_arc = AppKit.NSBezierPath.bezierPath()
        top_arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
            AppKit.NSMakePoint(cx, cy), outer_r - 0.8, 30.0, 160.0, False
        )
        AppKit.NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.55).setStroke()
        top_arc.setLineWidth_(1.4)
        top_arc.stroke()

        hub_circle = AppKit.NSBezierPath.bezierPathWithOvalInRect_(
            AppKit.NSMakeRect(cx - inner_r, cy - inner_r, inner_r * 2.0, inner_r * 2.0)
        )
        AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.08, 0.10, 0.17, 0.48).setFill()
        hub_circle.fill()
        AppKit.NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.45).setStroke()
        hub_circle.setLineWidth_(1.2)
        hub_circle.stroke()

        if self._selected_index is not None and 0 <= self._selected_index < len(self._items):
            sel = self._items[self._selected_index]
            top_symbol, sub_text = sel.icon, sel.label
        else:
            top_symbol = "keyboard" if self._mode_label == "Quick Key" else "gamecontroller"
            sub_text = f"{self._mode_label}\nA: Run · L/R: Flip"

        _draw_sf_symbol(top_symbol, cx, cy + 15.0, 22.0, 0.98)

        para = AppKit.NSMutableParagraphStyle.alloc().init()
        para.setAlignment_(AppKit.NSTextAlignmentCenter)
        sub_attrs = {
            AppKit.NSFontAttributeName: AppKit.NSFont.systemFontOfSize_weight_(
                10.5, AppKit.NSFontWeightSemibold
            ),
            AppKit.NSForegroundColorAttributeName: AppKit.NSColor.colorWithCalibratedWhite_alpha_(
                1.0, 0.96
            ),
            AppKit.NSParagraphStyleAttributeName: para,
            AppKit.NSShadowAttributeName: text_shadow,
        }
        s_str = Foundation.NSString.stringWithString_(sub_text)
        s_rect = AppKit.NSMakeRect(cx - inner_r + 8.0, cy - 34.0, (inner_r - 8.0) * 2.0, 32.0)
        s_str.drawInRect_withAttributes_(s_rect, sub_attrs)


class LiquidGlassOrb:
    """Translucent native macOS Liquid Glass radial Quick-Action Orb."""

    _SIZE = 340.0

    def __init__(self, items: list[OrbItem]) -> None:
        self.items = items
        self.is_open = False
        self.selected_index: int | None = None

        rect = AppKit.NSMakeRect(0.0, 0.0, self._SIZE, self._SIZE)
        win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            rect,
            AppKit.NSWindowStyleMaskBorderless,
            AppKit.NSBackingStoreBuffered,
            False,
        )
        win.setOpaque_(False)
        win.setBackgroundColor_(AppKit.NSColor.clearColor())
        win.setLevel_(AppKit.NSPopUpMenuWindowLevel)
        win.setIgnoresMouseEvents_(True)
        win.setHasShadow_(True)
        win.setCollectionBehavior_(
            AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
            | AppKit.NSWindowCollectionBehaviorTransient
        )

        canvas = _OrbCanvasView.alloc().initWithFrame_items_(rect, items)

        self._glass_view = None
        if hasattr(AppKit, "NSGlassEffectView"):
            glass = AppKit.NSGlassEffectView.alloc().initWithFrame_(rect)
            glass.setCornerRadius_(self._SIZE * 0.5)
            if hasattr(glass, "setStyle_"):
                glass.setStyle_(1)  # Clear untinted Liquid Glass
            glass.setTintColor_(None)
            self._glass_view = glass

            # Nested clear glass hub in the center
            hub_r = 56.0
            hub_rect = AppKit.NSMakeRect(
                self._SIZE * 0.5 - hub_r, self._SIZE * 0.5 - hub_r, hub_r * 2.0, hub_r * 2.0
            )
            hub_glass = AppKit.NSGlassEffectView.alloc().initWithFrame_(hub_rect)
            hub_glass.setCornerRadius_(hub_r)
            if hasattr(hub_glass, "setStyle_"):
                hub_glass.setStyle_(1)
            hub_glass.setTintColor_(
                AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.10, 0.16, 0.28, 0.14)
            )
            container = AppKit.NSView.alloc().initWithFrame_(rect)
            container.addSubview_(hub_glass)
            container.addSubview_(canvas)

            glass.setContentView_(container)
            win.setContentView_(glass)
        else:
            effect = AppKit.NSVisualEffectView.alloc().initWithFrame_(rect)
            effect.setMaterial_(AppKit.NSVisualEffectMaterialPopover)
            effect.setBlendingMode_(AppKit.NSVisualEffectBlendingModeBehindWindow)
            effect.setState_(AppKit.NSVisualEffectStateActive)
            effect.setWantsLayer_(True)
            layer = effect.layer()
            if layer is not None:
                layer.setCornerRadius_(self._SIZE * 0.5)
                layer.setMasksToBounds_(True)
            effect.addSubview_(canvas)
            win.setContentView_(effect)

        self._window = win
        self._canvas = canvas

    def set_items(self, items: list[OrbItem]) -> None:
        """Replace the radial Orb slices and redraw."""
        self.items = items
        self._canvas._items = items
        self._canvas.setNeedsDisplay_(True)

    def set_mode_label(self, mode_label: str) -> None:
        """Update the idle center hub label (e.g. 'Quick Action' or 'Quick Key')."""
        self._canvas._mode_label = mode_label
        self._canvas.setNeedsDisplay_(True)

    def set_tint(self, tint_name: str) -> None:
        if self._glass_view is None:
            return
        rgba = _ORB_TINTS.get(tint_name.lower())
        if rgba is None:
            self._glass_view.setTintColor_(None)
        else:
            self._glass_view.setTintColor_(
                AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(*rgba)
            )

    def show(self) -> None:
        dx, dy, dw, dh = active_display_frame()
        x = dx + (dw - self._SIZE) * 0.5
        y = dy + (dh - self._SIZE) * 0.5
        self._window.setFrameOrigin_(AppKit.NSMakePoint(x, y))
        self.selected_index = None
        self._canvas.setSelectedIndex_(None)
        self._window.orderFrontRegardless()
        self.is_open = True

    def hide(self) -> None:
        self._window.orderOut_(None)
        self.is_open = False
        self.selected_index = None

    def update_selection(self, stick_x: float, stick_y: float) -> int | None:
        idx = angle_to_slice_index(stick_x, stick_y, count=len(self.items))
        self.selected_index = idx
        self._canvas.setSelectedIndex_(idx)
        return idx

    def selected_item(self) -> OrbItem | None:
        if self.selected_index is not None and 0 <= self.selected_index < len(self.items):
            return self.items[self.selected_index]
        return None
