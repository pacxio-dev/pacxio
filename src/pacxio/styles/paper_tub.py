"""锥形纸杯 / 冰淇淋纸桶（paper_tub）：食品级淋膜纸板模切卷圆热封成型的独立纸容器。

与 `label_cone`（贴在已有塑料/玻璃容器上的不干胶贴标）不同，`paper_tub` 按真实制杯工艺出刀版：
- `front` 杯身扇形片：在成品可见高度 W 的基础上，上沿外扩卷口余量（rim_curl_mm，默认 6 mm）、
  下沿内扩咬底折边余量（bottom_fold_mm，默认 8 mm）、左侧加超声波/热封搭接边（seam_overlap_mm，默认 8 mm）；
  三处成型区记入 keep_clear（TB01 拦截误入的文字/条码，但底色图案照常铺满防露白）。
- `lid` 盖顶圆片（默认开启，直径默认 top_d + 4 mm）：套盖顶面独立可印刷面板，3D 直接贴到盖顶。
- `lid_skirt` 盖侧裙条（默认开启，高默认 max(12, 0.16·W) mm）：套盖侧壁环条，支持印刷品牌色带或文字，
  左侧留热封搭接禁区，3D 直接环绕贴到套盖侧裙。

平面坐标：印刷面朝看的人，原点在包围盒左下角。全部默认成型余量为【初值】，打样以制杯厂模具为准。
"""

from __future__ import annotations

import math
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from pacxio.geometry import Path, Segment, Vec, arc_segment
from pacxio.geometry.arcfit import ellipse
from pacxio.messages import t
from pacxio.model.common import Issue
from pacxio.model.dieline import Dieline, KeepClear, PanelRole
from pacxio.model.profile import Material, MaterialType, Profile
from pacxio.styles.corrugated import assemble

MIN_TUB_D_MM = 30.0
MIN_TUB_H_MM = 25.0
MIN_TAPER_DIFF_MM = 0.5
MIN_INNER_RHO_MM = 15.0
MAX_CONE_DEG = 330.0
SHEET_GAP_MM = 12.0


class PaperTubParams(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    L: float = Field(gt=0, description="Bottom outer diameter mm")
    W: float = Field(gt=0, description="Finished visible cup wall height mm")
    H: float = Field(default=1.0, gt=0, description="CLI compatibility placeholder; not used in the dieline")
    dim_basis: Literal["inner"] = "inner"
    top_d: float = Field(gt=0, description="Top rim outer diameter mm (typically larger than L)")
    rim_curl_mm: float = Field(
        default=6.0, ge=0.0, le=15.0, description="Top rim roll-curl forming allowance mm (provisional)"
    )
    bottom_fold_mm: float = Field(
        default=8.0, ge=0.0, le=18.0, description="Bottom knurl/fold-in allowance mm (provisional)"
    )
    seam_overlap_mm: float = Field(
        default=8.0, ge=0.0, le=20.0, description="Ultrasonic/heat-seal side seam overlap mm (provisional)"
    )
    lid: bool = Field(default=True, description="Include printable circular slip-on lid top blank")
    lid_d: float | None = Field(
        default=None, gt=0, description="Slip-on lid outer diameter mm (default top_d + 4)"
    )
    lid_skirt: bool = Field(
        default=True, description="Include printable slip-on lid skirt band (requires lid=true)"
    )
    lid_h: float | None = Field(
        default=None, gt=0, description="Slip-on lid skirt height mm (default max(12, 0.16 * W))"
    )


def tub_geometry(p: PaperTubParams) -> dict[str, Any]:
    """计算锥形纸桶可见锥台 + 卷口/咬底/搭接展开几何。"""
    r_bot, r_top, h = p.L / 2.0, p.top_d / 2.0, p.W
    dr = abs(r_top - r_bot)
    s_vis = math.hypot(h, dr)
    k = dr / s_vis  # sin(半锥角)
    apex = "below" if r_top > r_bot else "above"
    rho_bot = r_bot / k
    rho_top = r_top / k
    if apex == "below":
        cut_bot_rho = rho_bot - p.bottom_fold_mm
        cut_top_rho = rho_top + p.rim_curl_mm
    else:
        cut_bot_rho = rho_bot + p.bottom_fold_mm
        cut_top_rho = rho_top - p.rim_curl_mm
    rho_in = min(cut_bot_rho, cut_top_rho)
    rho_out = max(cut_bot_rho, cut_top_rho)
    rho_mid = (rho_bot + rho_top) / 2.0
    full_phi = 2.0 * math.pi * k
    seam_phi = p.seam_overlap_mm / rho_mid if p.seam_overlap_mm > 0 else 0.0
    phi = full_phi + seam_phi
    lid_d = float(p.lid_d) if p.lid_d is not None else float(p.top_d) + 4.0
    lid_h = float(p.lid_h) if p.lid_h is not None else max(12.0, round(0.16 * p.W, 1))
    return {
        "r_bottom": r_bot,
        "r_top": r_top,
        "height": h,
        "slant": s_vis,
        "k": k,
        "apex": apex,
        "vis_bottom_rho": rho_bot,
        "vis_top_rho": rho_top,
        "bottom_rho": cut_bot_rho,
        "top_rho": cut_top_rho,
        "rho_in": rho_in,
        "rho_out": rho_out,
        "full_phi": full_phi,
        "seam_phi": seam_phi,
        "phi": phi,
        "overlap": p.seam_overlap_mm,
        "rim_curl_mm": p.rim_curl_mm,
        "bottom_fold_mm": p.bottom_fold_mm,
        "lid_d": lid_d,
        "lid_h": lid_h,
    }


def _annular_sector(
    c: Vec, r_bot: float, r_top: float, a_left: float, a_right: float
) -> Path:
    def at(r: float, a: float) -> Vec:
        return c + Vec(math.cos(a), math.sin(a)) * r

    segs = [
        arc_segment(c, r_bot, a_left, a_right),
        Segment(at(r_bot, a_right), at(r_top, a_right)),
        arc_segment(c, r_top, a_right, a_left),
        Segment(at(r_top, a_left), at(r_bot, a_left)),
    ]
    return Path(segs, closed=True)


def _rect_path(x0: float, y0: float, x1: float, y1: float) -> Path:
    return Path.from_points([Vec(x0, y0), Vec(x1, y0), Vec(x1, y1), Vec(x0, y1)], closed=True)


class PaperTubStyle:
    id: ClassVar[str] = "paper_tub"
    name_zh: ClassVar[str] = "锥形纸杯 / 冰淇淋纸桶"
    refs: ClassVar[dict[str, str]] = {"family": "Paper cup / ice-cream tub"}
    version: ClassVar[str] = "0.1"
    material_types: ClassVar[frozenset[MaterialType]] = frozenset({"folding_carton"})

    def param_schema(self) -> type[PaperTubParams]:
        return PaperTubParams

    def validate(
        self, params: Any, material: Material, profile: Profile | None = None
    ) -> list[Issue]:
        p: PaperTubParams = params
        issues: list[Issue] = []
        if material.type not in self.material_types:
            issues.append(
                Issue(
                    id="S03",
                    message=t(
                        "Paper tubs require paperboard / PE cupstock, not {material}",
                        material=material.type,
                    ),
                    fix=t("Use cup_double_pe_300, cup_pe_280, cup_kraft_pe_300, or sbs_300"),
                )
            )
        if min(p.L, p.top_d) < MIN_TUB_D_MM:
            issues.append(
                Issue(
                    id="S03",
                    message=t(
                        "Cup diameter {d:g} mm is below the provisional minimum ({min:g} mm)",
                        d=min(p.L, p.top_d),
                        min=MIN_TUB_D_MM,
                    ),
                    fix=t("Increase L and top_d to at least {min:g} mm", min=MIN_TUB_D_MM),
                )
            )
        if p.W < MIN_TUB_H_MM:
            issues.append(
                Issue(
                    id="S03",
                    message=t(
                        "Cup height {h:g} mm is below the provisional minimum ({min:g} mm)",
                        h=p.W,
                        min=MIN_TUB_H_MM,
                    ),
                    fix=t("Increase W to at least {min:g} mm", min=MIN_TUB_H_MM),
                )
            )
        if abs(p.top_d - p.L) < MIN_TAPER_DIFF_MM:
            issues.append(
                Issue(
                    id="S03",
                    message=t("Top and bottom diameters are almost equal; a paper tub requires a tapered draft"),
                    fix=t("Set top_d at least 0.5 mm larger than L (typical gelato tub: 15–25 mm wider)"),
                )
            )
            return issues
        g = tub_geometry(p)
        if g["rho_in"] < MIN_INNER_RHO_MM:
            issues.append(
                Issue(
                    id="S03",
                    message=t(
                        "Inner fan radius after forming allowance is {r:.1f} mm (< {min:g} mm); taper is too steep",
                        r=g["rho_in"],
                        min=MIN_INNER_RHO_MM,
                    ),
                    fix=t("Reduce the difference between top_d and L, or reduce bottom_fold_mm"),
                )
            )
        if math.degrees(g["phi"]) > MAX_CONE_DEG:
            issues.append(
                Issue(
                    id="S03",
                    message=t(
                        "Unfolded cup fan spans {deg:.0f}° (over {max:g}°); too steep for standard cup blanks",
                        deg=math.degrees(g["phi"]),
                        max=MAX_CONE_DEG,
                    ),
                    fix=t("Reduce the taper angle (increase W or bring top_d closer to L)"),
                )
            )
        if p.lid and p.lid_d is not None and p.lid_d < p.top_d:
            issues.append(
                Issue(
                    id="S03",
                    message=t(
                        "Lid diameter {lid:g} mm is smaller than the cup top rim {top:g} mm",
                        lid=p.lid_d,
                        top=p.top_d,
                    ),
                    fix=t("Set lid_d to at least top_d + 2 mm for a slip-on lid"),
                )
            )
        return issues

    def advisories(
        self, params: Any, material: Material, profile: Profile | None = None
    ) -> list[Issue]:
        return []

    def expected_panel_sizes(
        self, params: Any, material: Material, profile: Profile
    ) -> dict[str, tuple[float, float]]:
        del material
        dl = self.generate(params, Material(type="folding_carton", caliper_mm=0.4), profile)
        out: dict[str, tuple[float, float]] = {}
        for panel in dl.panels:
            x0, y0, x1, y1 = panel.polygon.bbox()
            out[panel.id] = (x1 - x0, y1 - y0)
        return out

    def generate(self, params: Any, material: Material, profile: Profile) -> Dieline:
        p: PaperTubParams = params
        g = tub_geometry(p)
        up = 1.0 if g["apex"] == "below" else -1.0
        mid = math.pi / 2.0 if up > 0 else -math.pi / 2.0
        a_left = mid + g["phi"] / 2.0 * up
        a_right = mid - g["phi"] / 2.0 * up
        c = Vec(0.0, 0.0)

        fan = _annular_sector(c, g["bottom_rho"], g["top_rho"], a_left, a_right)
        fx0, fy0, fx1, fy1 = fan.bbox()
        polys: dict[str, tuple[PanelRole, Path]] = {"front": (PanelRole.BODY, fan)}
        cut_segs = list(fan.segments)
        keep: list[KeepClear] = []

        # 成型禁放重要信息区（卷口、咬底、热封搭接）
        if p.rim_curl_mm > 0:
            keep.append(
                KeepClear(
                    id="rim_curl",
                    kind="rim_curl",
                    path=_annular_sector(c, g["vis_top_rho"], g["top_rho"], a_left, a_right),
                    panel="front",
                )
            )
        if p.bottom_fold_mm > 0:
            keep.append(
                KeepClear(
                    id="bottom_fold",
                    kind="bottom_fold",
                    path=_annular_sector(c, g["bottom_rho"], g["vis_bottom_rho"], a_left, a_right),
                    panel="front",
                )
            )
        if g["seam_phi"] > 0:
            a_seam = a_left - up * g["seam_phi"]
            keep.append(
                KeepClear(
                    id="seam_overlap",
                    kind="overlap",
                    path=_annular_sector(c, g["bottom_rho"], g["top_rho"], a_left, a_seam),
                    panel="front",
                )
            )

        min_x, min_y, max_x, max_y = fx0, fy0, fx1, fy1
        cur_top = fy1
        cx_sheet = (fx0 + fx1) / 2.0
        lid_info: tuple[float, float, float] | None = None
        skirt_info: dict[str, float] | None = None

        if p.lid:
            lid_d = g["lid_d"]
            r_lid = lid_d / 2.0
            cx_lid = cx_sheet
            cy_lid = cur_top + SHEET_GAP_MM + r_lid
            fit = ellipse(cx_lid, cy_lid, r_lid, r_lid, 0.05)
            lid_path = Path(fit.segments, closed=True)
            polys["lid"] = (PanelRole.LID, lid_path)
            cut_segs.extend(lid_path.segments)
            lx0, ly0, lx1, ly1 = lid_path.bbox()
            min_x, min_y = min(min_x, lx0), min(min_y, ly0)
            max_x, max_y = max(max_x, lx1), max(max_y, ly1)
            cur_top = ly1
            lid_info = (lid_d, cx_lid, cy_lid)

            if p.lid_skirt:
                skirt_h = g["lid_h"]
                skirt_w = math.pi * lid_d + p.seam_overlap_mm
                sx0 = cx_sheet - skirt_w / 2.0
                sy0 = cur_top + SHEET_GAP_MM
                sx1 = sx0 + skirt_w
                sy1 = sy0 + skirt_h
                skirt_path = _rect_path(sx0, sy0, sx1, sy1)
                polys["lid_skirt"] = (PanelRole.BODY, skirt_path)
                cut_segs.extend(skirt_path.segments)
                if p.seam_overlap_mm > 0:
                    keep.append(
                        KeepClear(
                            id="lid_skirt_overlap",
                            kind="overlap",
                            path=_rect_path(sx0, sy0, sx0 + p.seam_overlap_mm, sy1),
                            panel="lid_skirt",
                        )
                    )
                min_x, min_y = min(min_x, sx0), min(min_y, sy0)
                max_x, max_y = max(max_x, sx1), max(max_y, sy1)
                skirt_info = {
                    "x0": sx0,
                    "y0": sy0,
                    "width": skirt_w,
                    "height": skirt_h,
                    "overlap": p.seam_overlap_mm,
                }

        outline = Path(cut_segs, closed=True)
        tub_meta: dict[str, Any] = {
            "kind": "paper_tub",
            **{k: (round(v, 6) if isinstance(v, float) else v) for k, v in g.items()},
            "centre": [round(-min_x, 6), round(-min_y, 6)],
            "a_left": a_left,
            "a_right": a_right,
            "wrap": True,
        }
        if lid_info is not None:
            lid_d, cx_lid, cy_lid = lid_info
            tub_meta["lid_panel"] = {
                "diameter": round(lid_d, 4),
                "cx": round(cx_lid - min_x, 6),
                "cy": round(cy_lid - min_y, 6),
            }
        if skirt_info is not None:
            tub_meta["lid_skirt_panel"] = {
                "x0": round(skirt_info["x0"] - min_x, 6),
                "y0": round(skirt_info["y0"] - min_y, 6),
                "width": round(skirt_info["width"], 4),
                "height": round(skirt_info["height"], 4),
                "overlap": round(skirt_info["overlap"], 4),
            }

        sheet_w, sheet_h = max_x - min_x, max_y - min_y
        meta: dict[str, Any] = {
            "name_zh": self.name_zh,
            "refs": dict(self.refs),
            "version": self.version,
            "layout": "paper_tub",
            "accuracy_level": "L0",
            "compensation_applied": False,
            "tub": tub_meta,
            "dims": {
                "width": sheet_w,
                "height": sheet_h,
                "diameter": p.L,
                "top_d": p.top_d,
                "tub_h": p.W,
            },
            "assumptions": [
                "锥形纸杯/纸桶按真实制杯展开：杯身扇形含上沿卷口余量、下沿咬底折边余量及侧边超声波/热封搭接余量（均为初值，以制杯厂模具为准）",
                "杯底圆片一般由制杯机单卷冲切，不在本印刷刀版内；冷饮/冰淇淋请选用双 PE 淋膜杯纸防冷凝软化",
            ],
        }
        dl = assemble(
            style_id=self.id,
            params=p,
            material=material,
            profile=profile,
            outline=outline,
            polys=polys,
            creases=[],
            inner_cuts=[],
            ups={},
            provisional=set(),
            meta=meta,
        )
        # KeepClear 同步平移到刀版坐标（与 assemble 的 shift 一致）
        from pacxio.geometry import Affine

        shift = Affine.translate(-min_x, -min_y)
        dl.keep_clear = [
            KeepClear(id=k.id, kind=k.kind, path=k.path.transformed(shift), panel=k.panel)
            for k in keep
        ]
        return dl


__all__ = ["PaperTubParams", "PaperTubStyle", "tub_geometry"]
