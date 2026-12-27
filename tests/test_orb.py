"""Unit tests for the Quick-Action Orb radial slice math and default items."""

from desktop_controller.bindings import MAX_ORB_ITEMS, ORB_ICON_CATALOG, default_orb_items
from desktop_controller.orb import angle_to_slice_index


def test_angle_to_slice_index_cardinals_and_deadzone() -> None:
    # Center deadzone -> None
    assert angle_to_slice_index(0.0, 0.0) is None
    assert angle_to_slice_index(0.1, 0.1) is None

    # 8 slices clockwise starting at 12 o'clock (0=+Y, 2=+X, 4=-Y, 6=-X)
    assert angle_to_slice_index(0.0, 1.0) == 0
    assert angle_to_slice_index(0.8, 0.8) == 1
    assert angle_to_slice_index(1.0, 0.0) == 2
    assert angle_to_slice_index(0.8, -0.8) == 3
    assert angle_to_slice_index(0.0, -1.0) == 4
    assert angle_to_slice_index(-0.8, -0.8) == 5
    assert angle_to_slice_index(-1.0, 0.0) == 6
    assert angle_to_slice_index(-0.8, 0.8) == 7

    # Dynamic 12-slice support
    assert angle_to_slice_index(0.0, 1.0, count=12) == 0
    assert angle_to_slice_index(1.0, 0.0, count=12) == 3
    assert angle_to_slice_index(0.0, -1.0, count=12) == 6
    assert angle_to_slice_index(-1.0, 0.0, count=12) == 9


def test_default_orb_items_and_icon_catalog() -> None:
    items = default_orb_items()
    assert len(items) == 8
    assert MAX_ORB_ITEMS == 12
    assert items[0].label == "Show Desktop"
    assert len(ORB_ICON_CATALOG) >= 10
