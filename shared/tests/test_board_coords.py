"""Tests for shared.board_coords coord-system translation + assertion."""
from __future__ import annotations

import pytest

from shared.board_coords import assert_inside_outline, manifest_to_board


class TestManifestToBoard:
    def test_corner_origin_maps_to_negative_centered(self):
        # 50 x 50 board, manifest corner (3, 3) -> centered (-22, -22)
        assert manifest_to_board((3.0, 3.0), 50.0, 50.0) == (-22.0, -22.0)

    def test_opposite_corner(self):
        # Manifest (47, 47) on 50x50 -> centered (+22, +22)
        assert manifest_to_board((47.0, 47.0), 50.0, 50.0) == (22.0, 22.0)

    def test_center_maps_to_origin(self):
        # Manifest (25, 25) on 50x50 -> centered (0, 0)
        assert manifest_to_board((25.0, 25.0), 50.0, 50.0) == (0.0, 0.0)

    def test_rectangular_board(self):
        # 60 wide x 40 tall, manifest (60, 0) -> centered (+30, -20)
        assert manifest_to_board((60.0, 0.0), 60.0, 40.0) == (30.0, -20.0)


class TestAssertInsideOutline:
    def test_centered_point_passes(self):
        assert_inside_outline((0.0, 0.0), 50.0, 50.0)  # no raise

    def test_edge_point_passes_with_zero_margin(self):
        # On the edge is OK with zero margin
        assert_inside_outline((25.0, 0.0), 50.0, 50.0, margin_mm=0.0)

    def test_off_board_raises(self):
        # The keychain bug case: (47, 47) sits well outside a 50x50 centered outline.
        with pytest.raises(ValueError, match=r"outside.*outline"):
            assert_inside_outline((47.0, 47.0), 50.0, 50.0)

    def test_margin_pushes_point_outside(self):
        # 24 from center on a 50x50 board is 1 mm from the edge; a 2 mm
        # margin (e.g. a 4 mm drill) makes it overflow.
        with pytest.raises(ValueError, match=r"outside.*outline"):
            assert_inside_outline((24.0, 0.0), 50.0, 50.0, margin_mm=2.0)

    def test_margin_within_bounds_passes(self):
        # 20 from center on a 50x50 board is 5 mm from the edge; a 2 mm
        # margin still leaves 3 mm clear.
        assert_inside_outline((20.0, 0.0), 50.0, 50.0, margin_mm=2.0)
