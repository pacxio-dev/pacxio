"""Tests for double-layer folded hanging cartons (default hanger_layers=2)."""

from __future__ import annotations

from pacxio.engine.ecma import recipe as ecma_recipe
from pacxio.engine.style import StructureStyle
from pacxio.layout.spaces import body_strip
from pacxio.mockup.foldcheck import fold_clashes
from pacxio.model.profile import load_profile, resolve_material
from pacxio.styles import get_style

PROFILE = load_profile("default")
CARTON_MAT = resolve_material("silver_card_350")


def test_hanger_styles_default_to_double_folded_with_upright_front_frame() -> None:
    for sid in ("rte_hanger", "ste_hanger", "snaplock_hanger", "autolock_hanger"):
        style = get_style(sid)
        p = style.param_schema()(L=85, W=40, H=145)
        dl = style.generate(p, CARTON_MAT, PROFILE)
        pids = {pan.id for pan in dl.panels}
        assert {"hanger", "hanger_back"} <= pids, sid

        hanger = dl.panel("hanger")
        hback = dl.panel("hanger_back")
        # Front-facing folded layer folds 180° forward, so its flat frame is rotated 180°
        assert hanger.frame.a == 1 and hanger.frame.d == 1
        assert hback.frame.a == -1 and hback.frame.d == -1

        # Exact vertical mirror across the fold crease: matching areas and aligned double holes
        assert abs(hanger.polygon.shape_area() - hback.polygon.shape_area()) < 1e-3
        cut_ids = {e.id for e in dl.edges}
        assert {"cut_hang_hanger", "cut_hang_hanger_back"} <= cut_ids
        assert "crease_hanger_back" in cut_ids

        # S06 fold collision check passes cleanly
        clashes = fold_clashes(dl)
        assert not clashes, (sid, clashes)

        # space="body" remains available on hanging cartons
        strip = body_strip(dl)
        assert "hanger" not in strip.walls and "hanger_back" not in strip.walls


def test_hanger_single_layer_opt_out_still_works() -> None:
    style = get_style("rte_hanger")
    p = style.param_schema()(L=85, W=40, H=145, hanger_layers=1)
    dl = style.generate(p, CARTON_MAT, PROFILE)
    pids = {pan.id for pan in dl.panels}
    assert "hanger" in pids and "hanger_back" not in pids


def test_ecma_a20_21_structure_defaults_to_double_folded_hanger() -> None:
    style = StructureStyle()
    rec = ecma_recipe("A20.21.01.01", 85, 40, 145)
    p = style.param_schema().model_validate(rec)
    dl = style.generate(p, CARTON_MAT, PROFILE)
    pids = {pan.id for pan in dl.panels}
    assert {"hanger", "hanger_back"} <= pids
    assert dl.panel("hanger_back").frame.a == -1
    assert dl.panel("hanger_back").frame.d == -1
    strip = body_strip(dl)
    assert "hanger" not in strip.walls and "hanger_back" not in strip.walls
