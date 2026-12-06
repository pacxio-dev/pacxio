"""Hanging cartons: upright rear header and a front-hinged tuck lid."""

import math
from typing import Any, ClassVar, Literal

from pydantic import Field

from pacxio.geometry import Affine, Path, Segment, Vec, arc_segment
from pacxio.messages import t
from pacxio.model.common import Issue
from pacxio.model.dieline import PanelRole
from pacxio.model.profile import Material, Profile, load_profile
from pacxio.styles.components.base import Piece
from pacxio.styles.components.carton import RteDims, _crease
from pacxio.styles.components.holes import Hanger, HoleParams, hanging_hole
from pacxio.styles.components.tube4 import Tube4, TubeBody
from pacxio.styles.components.tuck import TuckTop
from pacxio.styles.lockbottom import (
    AutolockParams,
    AutolockStyle,
    SnaplockParams,
    SnaplockStyle,
)
from pacxio.styles.rte import RteParams, RteStyle, resolve
from pacxio.styles.ste import SteStyle


class HangerParams(HoleParams, RteParams):
    hang_hole: Literal["none", "round", "euro"] = "euro"
    hanger_layers: Literal[1, 2] = 2
    hanger_h: float = Field(default=35, ge=20, le=100)
    hanger_radius: float = Field(default=4, ge=0)


class SnapHangerParams(HangerParams, SnaplockParams):
    pass


class AutoHangerParams(HangerParams, AutolockParams):
    pass


def hanger_piece(p: HoleParams, h: float, radius: float, x0: float, x1: float, y: float,
                 wall: str, layers: int = 2) -> Piece:  # fmt: skip
    """挂板（顶端画法：从 y 往 +y 直立伸出），彩盒和开槽箱共用（2026-11-07 合并，GEOMETRY_ENGINE.md §20）。

    layers = 1：单层，挂孔离远边 hole_top；
    layers = 2（默认）：双层对折，第一层高 h（顶部对称倒圆角）+ 对折压线 + 第二层高 h（镜像对称倒圆角、
    远端直角平齐盒顶），向前 180° 对折贴合粘牢后正反皆为印刷面、双层顶部圆角与双层挂孔精准重合、
    底缘无白色纸背外露。"""
    first = Hanger(h, radius).contour(x0, x1, y)
    hole = hanging_hole(p, first, "hanger")
    if layers == 1:
        return Piece(
            outline=first.segments[:-1],
            panels={"hanger": (PanelRole.BODY, first)},
            creases=[_crease(f"crease_{wall}_hanger", (x0, y), (x1, y), [wall, "hanger"])],
            inner_edges=[hole] if hole else [],
        )
    r = radius
    # 第二层（hanger_back）与第一层关于对折线 y + h 精确镜像：
    # 靠近对折线的两角对称倒圆角 r，远端两角保持直角（180° 折下后齐平落到盒顶 y，不露第一层白背）
    second_outer: list[Segment] = []
    if r:
        second_outer.append(arc_segment(Vec(x1 - r, y + h + r), r, -math.pi / 2, 0.0))
    second_outer.extend([
        Segment(Vec(x1, y + h + r), Vec(x1, y + 2 * h)),
        Segment(Vec(x1, y + 2 * h), Vec(x0, y + 2 * h)),
        Segment(Vec(x0, y + 2 * h), Vec(x0, y + h + r)),
    ])
    if r:
        second_outer.append(arc_segment(Vec(x0 + r, y + h + r), r, math.pi, 3 * math.pi / 2))
    second = Path([Segment(Vec(x0 + r, y + h), Vec(x1 - r, y + h)), *second_outer], closed=True)

    first_right: list[Segment] = [Segment(Vec(x1, y), Vec(x1, y + h - r))]
    if r:
        first_right.append(arc_segment(Vec(x1 - r, y + h - r), r, 0.0, math.pi / 2))
    first_left: list[Segment] = []
    if r:
        first_left.append(arc_segment(Vec(x0 + r, y + h - r), r, math.pi / 2, math.pi))
    first_left.append(Segment(Vec(x0, y + h - r), Vec(x0, y)))
    outline = [*first_right, *second_outer, *first_left]

    holes = []
    if hole is not None:
        back = Affine(1, 0, 0, -1, 0, 2 * (y + h))
        holes = [hole, hole.model_copy(update={"id": "cut_hang_hanger_back", "panels": ["hanger_back"],
                                               "segments": [back.apply_segment(q) for q in hole.segments]})]  # fmt: skip
    return Piece(
        outline=outline,
        panels={"hanger": (PanelRole.BODY, first), "hanger_back": (PanelRole.BODY, second)},
        creases=[
            _crease(f"crease_{wall}_hanger", (x0, y), (x1, y), [wall, "hanger"]),
            _crease("crease_hanger_back", (x0 + r, y + h), (x1 - r, y + h), ["hanger", "hanger_back"]),
        ],  # fmt: skip
        inner_edges=holes,
    )


def _hanger_piece(
    p: HangerParams, d: RteDims, body: TubeBody, wall: str = "back", layers: int | None = None
) -> Piece:
    """挂板：wall 上沿直立伸出（现有挂钩盒挂 back；几何引擎的另一种面号挂 front）。"""
    port = body.ports[f"{wall}.top"]
    x0, x1 = sorted((port.start.x, port.end.x))
    n_layers = p.hanger_layers if layers is None else layers
    return hanger_piece(p, p.hanger_h, p.hanger_radius, x0, x1, d.hb, wall, n_layers)


class HangerStyle(RteStyle):
    id: ClassVar[str] = "rte_hanger"
    name_zh: ClassVar[str] = "挂钩反插盒"
    refs: ClassVar[dict[str, str]] = {"design": "背面双层对折挂板 + 正面插舌顶盖；ECMA 待核对"}
    version: ClassVar[str] = "0.3.0-c1"  # 0.3.0：默认双层对折挂板 + 顶角对称圆角（2026-12-06）
    bottom_lid_on: ClassVar[str] = "back"  # 顶盖改挂 front 后，反插底盖须在对面。

    def param_schema(self) -> type[HangerParams]:
        return HangerParams

    def _top(self, p: RteParams, d: RteDims, body: TubeBody) -> Piece:
        assert isinstance(p, HangerParams)
        return TuckTop(d, p.friction_lock, lid_on="front", slit=p.tuck_slit).build(
            body, {"back": _hanger_piece(p, d, body)}
        )

    def validate(
        self, params: Any, material: Material, profile: Profile | None = None
    ) -> list[Issue]:
        errors = super().validate(params, material, profile)
        if errors:
            return errors
        try:
            d = resolve(params, material, profile or load_profile("default"))
            _hanger_piece(params, d, Tube4().build(d))
        except ValueError as e:
            errors.append(
                Issue(
                    id="S03",
                    message=str(e),
                    fix=t(
                        "Increase the hanger panel size, or reduce the radius or hole width and adjust hole_top"
                    ),
                )
            )
        return errors

    def expected_panel_sizes(
        self, params: Any, material: Material, profile: Profile
    ) -> dict[str, tuple[float, float]]:
        d = resolve(params, material, profile)
        sizes = {
            **super().expected_panel_sizes(params, material, profile),
            "hanger": (d.wb, params.hanger_h),
        }
        if getattr(params, "hanger_layers", 2) == 2:
            sizes["hanger_back"] = (d.wb, params.hanger_h)
        return sizes


class SteHangerStyle(HangerStyle, SteStyle):
    id: ClassVar[str] = "ste_hanger"
    name_zh: ClassVar[str] = "挂钩同插盒"
    bottom_lid_on: ClassVar[str] = "front"  # 同向插舌：上下盖仍挂同一面。


class SnaplockHangerStyle(HangerStyle, SnaplockStyle):
    id: ClassVar[str] = "snaplock_hanger"
    name_zh: ClassVar[str] = "挂钩扣底盒"

    def param_schema(self) -> type[SnapHangerParams]:
        return SnapHangerParams


class AutolockHangerStyle(HangerStyle, AutolockStyle):
    id: ClassVar[str] = "autolock_hanger"
    name_zh: ClassVar[str] = "挂钩自动锁底盒"

    def param_schema(self) -> type[AutoHangerParams]:
        return AutoHangerParams
