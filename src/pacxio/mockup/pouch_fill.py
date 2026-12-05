"""软袋装满后的样子（ 节第二步）与膜的变形量（PO05 用）。

做法（L0 近似，数值【初值】）：
- 每面在封边以内往外鼓：截面 sin(πt)^p，封边处为 0、中间最高；鼓起量 fill（0–1）× puff_k × 内容区短边。
  自立袋越往下越鼓，底褶撑开成底（半深 = fill × base_k × 底褶深），袋子立在底上；背封袋带风琴时，
  两侧风琴按折半的两片撑开（中间那道折往里收）。
- 膜不能伸长：每一行、每一列按弧长把点往里收（鼓得越高、两边收得越多，所以袋子装满后腰会收进去）。
  行、列各自收完以后两个方向耦合不上的部分（双曲面）就是膜要变形的量——实物上表现为褶皱、图文扭曲，
  集中在封边转角处。PO05 拿这个量查小字和条码。
- 图文按刀版上的位置一格一格贴上去（每格一张小贴图），所以贴图和膜的面积对应、不会被"拉开"。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from PIL import Image

from pacxio.export.canvas import _Map
from pacxio.geometry import Path as GPath
from pacxio.geometry import path_to_polygon
from pacxio.mockup.fold import BoxModel, Face
from pacxio.mockup.pouch import FILM_RGB, crimp_art, face_rect
from pacxio.mockup.render import AMBIENT, FILL_LIGHT, FILL_WEIGHT, KEY_LIGHT, KEY_WEIGHT
from pacxio.model.dieline import Dieline
from pacxio.model.job import Job
from pacxio.model.profile import PouchRules

PROFILE_P = 1.0  # 鼓起截面 sin(πt)^p：p < 1 封边处无限陡，膜做不到（PO05 的变形量会随网格变），用 1
EPS_MM = 0.15  # 封边处正、背两层膜之间（只为不闪烁）
FIN_GAP_MM = 0.3  # 背封中缝贴在背面上，往外让一点
STANDUP_RISE = 0.3  # 自立袋顶封往下多长一段（× 袋高）鼓到位
STANDUP_FALL = 0.45  # 底部撑开的影响往上到多高（× 袋高）
GRID = (24, 32)  # 静态效果图每面切多少格（横 × 竖）
SCENE_GRID = (10, 14)  # 旧工作台 3D 粗网格（保留兼容）
WEBGL_GRID = (24, 36)  # 工作台光滑网格 3D（每面共享一张高分贴图，无块状三角面）
STRAIN_STEP_MM = 2.0  # PO05 算变形量的网格
TEX_PX_PER_MM = 6.0
BASE_ROWS = 4
GUSSET_REACH = 2.0  # 背封袋侧风琴从上下封往里多长（× 褶深）撑到位
# 自立袋效果图的样子（2026-11-15，"立不起来"重做；只管看，PO05 变形量仍按上面的物理近似）【初值】：
# 拉链带以上压平、顶封一条直线；往下鼓到 body，截面更饱满（sin^LOOK_P）；到底变成椭圆底（sin^0.5），
# 底深不超过 LOOK_BASE_MAX × 袋宽（真实自立袋底面约宽的一半）；膜不伸长要收的宽度只收 LOOK_NARROW（其余在实物上是褶皱）
LOOK_P = 0.65
LOOK_NARROW = 0.35
LOOK_BASE_MAX = 0.3  # 每面（半深）
LOOK_RISE = 0.22  # 拉链带下沿往下多长（× 袋高）鼓到位
# 八边封平底袋效果图的样子（只管看，PO05 变形量仍按物理近似）：
# 底部与下半段立成方正盒形，腰部以上沿深度平滑直线收向平直全宽顶封，侧风琴沿中线向内折出锐利 V 折，
# 正背仅保留轻微柔和的充盈张力（不鼓成圆枕、顶封不内凹缺口）。
FLAT_TOP_HALF_MM = 0.28  # 顶封压合带半厚（正背热封贴合厚度 ≈ 0.86 mm）
FLAT_WAIST_KNEE = 0.16  # 腰部圆滑过渡占比
FLAT_SEAL_BEVEL = 0.055  # 顶封热合线下方短促收口过渡（清晰呈现平压热封折线）
FLAT_PUFF_K = 0.05  # 正背腹部极轻充盈系数（× 半深，不超过 0.018 × 袋宽）
FLAT_FIN_VIS_MM = 1.8  # 背中缝在效果图里呈现的细窄折缝宽
FLAT_GUSSET_COLS = 12  # 侧风琴横向分格（偶数：中线 q=0.5 正好落在折痕列上）
FLAT_FLANGE_THICK_MM = 0.34  # 八边封压合棱边半厚（总厚 ≈ 0.68 mm）

Vec3 = tuple[float, float, float]


@dataclass
class Sheet:
    """一张膜（正面 / 背面 / 侧风琴 / 中缝 / 底）：网格点的三维位置和刀版上的位置。

    pos、flat 都是 (行, 列, ·)：行从上到下，列从左到右（从袋子外面看）。flat 为 None 的不印刷（底）。"""

    key: str
    label: str
    group: int
    pos: np.ndarray
    flat: np.ndarray | None
    rgb: tuple[int, int, int] = (230, 230, 228)
    crease_col: int | None = None  # 锐折所在列（如侧风琴内折中线），左右两侧分开算法向


def pouch_fill(job: Job | None, rules: PouchRules) -> float:
    fill = job.pouch.fill if job is not None and job.pouch is not None else None
    return rules.fill_default if fill is None else float(fill)


def _bump(t: np.ndarray) -> np.ndarray:
    return np.asarray(np.sin(np.pi * np.clip(t, 0.0, 1.0)) ** PROFILE_P)


def _pull(coord: np.ndarray, z: np.ndarray, axis: int, anchor: int) -> np.ndarray:
    """膜不伸长：沿 axis 每一段在平面上的投影 = √(原长² − 高差²)；anchor 那一格位置不动。"""
    dc = np.diff(coord, axis=axis)
    dz = np.diff(z, axis=axis)
    step = np.sign(dc) * np.sqrt(np.maximum(dc**2 - dz**2, 0.0))
    first = np.take(coord, [0], axis=axis)
    out = np.concatenate([first, first + np.cumsum(step, axis=axis)], axis=axis)
    shift = np.take(coord, [anchor], axis=axis) - np.take(out, [anchor], axis=axis)
    return np.asarray(out + shift)


def _grid(w: float, h: float, nu: int, nv: int) -> tuple[np.ndarray, np.ndarray]:
    """面局部坐标网格：x 从左到右 0..w，y（向上）从上到下 h..0。"""
    return np.meshgrid(np.linspace(0.0, w, nu + 1), np.linspace(h, 0.0, nv + 1))


def _panel_x0(dl: Dieline, pid: str) -> float:
    return float(dl.panel(pid).polygon.bbox()[0])


def filled_sheets(
    dl: Dieline,
    fill: float,
    rules: PouchRules,
    grid: tuple[int, int] = GRID,
    open_gusset: bool = True,
    look: bool = False,
) -> list[Sheet]:
    """装满后的各张膜；坐标 mm，原点在包围盒左前下角，z 向上，正面朝 -y。

    look：效果图用的样子（自立袋顶封平直、底撑成椭圆、立得住）；False 是 PO05 用的物理近似。"""
    info = dl.style_meta["pouch"]
    nu, nv = grid
    nu += nu % 2  # 背封袋背面在中缝处分两半：中缝落在网格线上
    if info["kind"] in ("pouch_backseal", "pouch_flat_bottom"):
        sheets = _backseal(dl, info, fill, rules, nu, nv, open_gusset, look)
    else:
        sheets = _two_face(dl, info, fill, rules, nu, nv, look)
    lo = np.min([s.pos.reshape(-1, 3).min(axis=0) for s in sheets], axis=0)
    for s in sheets:
        s.pos = s.pos - lo
    return sheets


def _standup_look(info: dict[str, Any], fill: float, rules: PouchRules, x0: np.ndarray,
                  y0: np.ndarray, t: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:  # fmt: skip
    """效果图用的自立袋：返回 (x, 高度 v, 每面鼓起 z)。修长利落微鼓、顶封/拉链带以上平、底椭圆贴地。"""
    w, h, s = float(info["width"]), float(info["height"]), float(info["seal"])
    g = float(info.get("gusset") or 0.0)
    top = h - (float(info.get("zip_top") or 0) + float(info.get("zip_w") or 0) if info.get("zipper") else s)
    rise = np.sin(np.pi / 2 * np.clip((top - y0) / (LOOK_RISE * h), 0.0, 1.0))
    fall = np.clip(1 - y0 / (STANDUP_FALL * h), 0.0, 1.0) ** 2
    t_sleek = 0.50 * t
    base = min(fill * 0.72 * rules.base_k * g, 0.22 * w)
    u = np.clip((x0 - s) / (w - 2 * s), 0.0, 1.0)
    p = LOOK_P + (0.5 - LOOK_P) * fall  # 越往下越接近椭圆
    z = np.sin(np.pi * u) ** p * rise * (t_sleek + (base - t_sleek) * fall)
    x_phys = _pull(x0, z, axis=1, anchor=x0.shape[1] // 2)
    return x0 + LOOK_NARROW * (x_phys - x0), y0.copy(), z


def _two_face(
    dl: Dieline, info: dict[str, Any], fill: float, rules: PouchRules, nu: int, nv: int,
    look: bool = False,
) -> list[Sheet]:  # fmt: skip
    w, h, s = float(info["width"]), float(info["height"]), float(info["seal"])
    standup = info["kind"] == "pouch_standup"
    x0, y0 = _grid(w, h, nu, nv)
    a = _bump((x0 - s) / (w - 2 * s))
    t = fill * rules.puff_k * min(w - 2 * s, h - 2 * s)
    if standup and look and info.get("shape") != "custom":
        x, v, z = _standup_look(info, fill, rules, x0, y0, t)
    elif standup:
        g = float(info.get("gusset") or 0.0)
        rise = np.sin(np.pi / 2 * np.clip((h - s - y0) / (STANDUP_RISE * h), 0.0, 1.0)) ** PROFILE_P
        base = fill * rules.base_k * g
        fall = np.clip(1 - y0 / (STANDUP_FALL * h), 0.0, 1.0) ** 2
        z = a * rise * (t + (base - t) * fall)
    else:
        t_eff = 0.45 * t if look else t
        z = t_eff * a * _bump((y0 - s) / (h - 2 * s))
    if not (standup and look and info.get("shape") != "custom"):
        if info.get("shape") == "custom":  # 异形：按离封边内沿的距离鼓（外面是废边，不鼓）
            z = _shape_bulge(dl, x0, y0, s, fill, rules)
        x = _pull(x0, z, axis=1, anchor=nu // 2)
        v = _pull(y0, z, axis=0, anchor=nv if standup else nv // 2)
    front = np.stack([x, -(EPS_MM + z), v], axis=-1)
    back = np.stack([x, EPS_MM + z, v], axis=-1)[:, ::-1]  # 从背后看：左边是正面的右边
    fx, bx = _panel_x0(dl, "front"), _panel_x0(dl, "back")
    sheets = [
        Sheet("front", "正面", 0, front, np.stack([fx + x0, y0], axis=-1)),
        Sheet("back", "背面", 1, back, np.stack([bx + x0, y0], axis=-1)),
    ]
    if standup:  # 底：正、背两面的下沿之间撑开（不印刷，按膜的本色）
        k = np.linspace(0.0, 1.0, BASE_ROWS + 1)[:, None, None]
        pos = front[-1][None] * (1 - k) + back[-1, ::-1][None] * k
        sheets.append(Sheet("base", "底", 2, pos, None))
    if info.get("spout"):
        sheets += _spout(front, back, x0, y0, info, rules, 24 if nu >= 20 else 12)
    return sheets


def _shape_bulge(
    dl: Dieline, x0: np.ndarray, y0: np.ndarray, s: float, fill: float, rules: PouchRules
) -> np.ndarray:
    """异形小袋：封边内沿以内按离内沿的距离鼓起 sin(π/2 · d / d_max)，封边和外面的废边不鼓。"""
    from shapely import contains_xy, distance
    from shapely.geometry import Point

    cut = next(e for e in dl.inner_cuts() if e.id == "cut_shape_front")
    inner = path_to_polygon(GPath(cut.segments, closed=True)).buffer(-s, join_style="mitre")
    if inner.is_empty:
        return np.zeros_like(x0)
    fx = _panel_x0(dl, "front")
    px, py = fx + x0, y0
    inside = contains_xy(inner, px, py)
    dist = np.where(inside, distance(inner.exterior, [Point(a, b) for a, b in zip(px.ravel(), py.ravel(), strict=True)]
                                     ).reshape(px.shape), 0.0)  # fmt: skip
    dmax = max(float(dist.max()), 1e-6)
    t = (
        fill * rules.puff_k * 2 * dmax
    )  # 同方袋：鼓起 ≈ puff_k × 内容区短边（短边 ≈ 2 × 最大内切距离）
    return np.asarray(t * np.sin(np.pi / 2 * np.clip(dist / dmax, 0.0, 1.0)))


SPOUT_RGB = ((236, 236, 232), (214, 216, 218))  # 嘴、盖


def _spout(front: np.ndarray, back: np.ndarray, x0: np.ndarray, y0: np.ndarray, info: dict[str, Any],
           rules: PouchRules, segments: int) -> list[Sheet]:  # fmt: skip
    """吸嘴：嘴管 + 盖（圆柱），装在袋口正中或右上斜角；轴线朝外。"""
    sp = info["spout"]
    d = float(sp["d"])
    lx, ly = float(sp["at"][0]), float(sp["at"][1])
    nv, nu = front.shape[0] - 1, front.shape[1] - 1
    w, h = float(x0[0, -1]), float(y0[0, 0])
    fi, fj = min(lx / w * nu, nu - 1e-6), min((h - ly) / h * nv, nv - 1e-6)
    i, j = int(fi), int(fj)
    a, c = fi - i, fj - j

    def at(g: np.ndarray) -> np.ndarray:
        return np.asarray(g[j, i] * (1 - a) * (1 - c) + g[j, i + 1] * a * (1 - c)
                          + g[j + 1, i] * (1 - a) * c + g[j + 1, i + 1] * a * c)  # fmt: skip

    mid = (at(front) + at(back[:, ::-1])) / 2  # 正背两层中间
    ang = math.radians(float(sp["angle"]))
    axis = np.array([math.sin(ang), 0.0, math.cos(ang)])  # 0° 朝上；45° 朝右上
    e1 = np.array([math.cos(ang), 0.0, -math.sin(ang)])
    e2 = np.array([0.0, 1.0, 0.0])
    base = mid - axis * rules.spout_base_h_mm * 0.4  # 底座一部分焊在袋口里
    parts = [(d / 2 + 1.5, 0.0, rules.spout_base_h_mm * 0.4 + 8.0, SPOUT_RGB[0]),
             (d / 2 + 5.0, rules.spout_base_h_mm * 0.4 + 8.0, rules.spout_base_h_mm * 0.4 + 22.0, SPOUT_RGB[1])]  # fmt: skip
    theta = np.linspace(0.0, 2 * np.pi, segments + 1)
    out = []
    for k, (r, z0, z1, rgb) in enumerate(parts):
        zz = np.linspace(z1, z0, 3)[:, None, None]  # 行：上 → 下
        ring = np.cos(theta)[None, :, None] * e1 + np.sin(theta)[None, :, None] * e2
        pos = base + axis * zz + r * ring
        tl, tr, bl = pos[0, 0], pos[0, 1], pos[1, 0]
        if np.cross(bl - tl, tr - tl) @ (tl - (base + axis * zz[0, 0, 0])) < 0:
            pos = pos[:, ::-1]
        out.append(Sheet(f"spout_{k}", "吸嘴", 7, pos, None, rgb))
        top = base + axis * z1  # 顶面：圆片
        rr = np.linspace(r, 0.0, 3)[:, None, None]
        disc = top + rr * ring
        tl, tr, bl = disc[0, 0], disc[0, 1], disc[1, 0]
        if np.cross(bl - tl, tr - tl) @ axis < 0:
            disc = disc[:, ::-1]
        out.append(Sheet(f"spout_{k}_top", "吸嘴", 7, disc, None, rgb))
    return out


def _seal_flange(
    key: str,
    label: str,
    group: int,
    root_pts: np.ndarray,
    out_dir: np.ndarray,
    widths: np.ndarray,
    half_thick: float,
    flat_edge: np.ndarray,
    inset_mm: float = 0.25,
) -> list[Sheet]:
    """生成一条热封粘合棱边（三面闭合薄片：两侧面 + 外缘薄边），确保每面法向严格朝外。"""
    n = root_pts.shape[0]
    if n < 2 or float(widths.max()) <= 1e-4:
        return []
    d = np.asarray(out_dir, dtype=np.float64)
    d = d / max(float(np.linalg.norm(d)), 1e-12)
    tang = np.gradient(root_pts, axis=0)
    tang = tang / np.maximum(np.linalg.norm(tang, axis=-1, keepdims=True), 1e-12)
    side_n = np.cross(tang, d[None, :])
    side_n = side_n / np.maximum(np.linalg.norm(side_n, axis=-1, keepdims=True), 1e-12)
    base = root_pts - inset_mm * d[None, :]
    tip = root_pts + widths[:, None] * d[None, :]
    b_p, b_m = base + half_thick * side_n, base - half_thick * side_n
    t_p, t_m = tip + half_thick * side_n, tip - half_thick * side_n
    for arr in (b_p, b_m, t_p, t_m):
        arr[..., 2] = np.maximum(arr[..., 2], 0.0)
    f2 = np.stack([flat_edge, flat_edge], axis=1)
    out: list[Sheet] = []
    for suf, c0, c1, want in (
        ("a", b_p, t_p, side_n[n // 2]),
        ("b", t_m, b_m, -side_n[n // 2]),
        ("tip", t_p, t_m, d),
    ):
        pos = np.stack([c0, c1], axis=1)
        fl = f2
        mid = n // 2
        i0 = min(mid, n - 2)
        dv = pos[i0 + 1, 0] - pos[i0, 0]
        du = pos[i0, 1] - pos[i0, 0]
        if float(np.cross(dv, du) @ want) < 0.0:
            pos = pos[:, ::-1]
            fl = fl[:, ::-1]
        out.append(Sheet(f"{key}_{suf}", label, group, pos, fl))
    return out


def _flat_bottom_y_vals(
    h: float, y_seal: float, y_tear: float | None, r_top: float, nv: int
) -> tuple[np.ndarray, int]:
    """构造平底袋竖向采样行（从 h 到 0），在顶角圆弧、撕口、热封线、底封边处精准落点。"""
    body = np.linspace(y_seal, 0.0, max(12, nv))
    anchors = [
        h,
        h - 0.55,
        h - 1.35,
        h - r_top,
        y_seal + 0.55,
        y_seal,
        max(0.0, y_seal - 1.6),
        max(0.0, y_seal - 4.2),
        min(3.5, y_seal),
        min(1.0, y_seal),
        0.0,
    ]
    if y_tear is not None:
        anchors.extend([y_tear + 1.35, y_tear, y_tear - 1.35])
    raw = np.sort(np.concatenate([body, np.array(anchors, dtype=np.float64)]))[::-1]
    keep = [float(raw[0])]
    for val in raw[1:]:
        fv = float(val)
        if abs(fv - keep[-1]) >= 0.30 or abs(fv - y_seal) < 1e-6 or (
            y_tear is not None and abs(fv - y_tear) < 1e-6
        ):
            keep.append(fv)
    if keep[-1] != 0.0:
        keep.append(0.0)
    arr = np.array(keep, dtype=np.float64)
    j_seal = int(np.argmin(np.abs(arr - y_seal)))
    arr[j_seal] = y_seal
    return arr, j_seal


def _flat_bottom_look(
    dl: Dieline,
    info: dict[str, Any],
    fill: float,
    rules: PouchRules,
    nu: int,
    nv: int,
) -> list[Sheet]:
    """八边封平底袋效果图的建筑盒形：平压热封顶带（带撕口与微圆角）、四条立边热封棱、底封边与内折风琴。"""
    w, h = float(info["width"]), float(info["height"])
    end, fin, g = float(info["seal"]), float(info["fin"]), float(info["gusset"])
    low, depth = float(info["bottom_seal"]), float(info["depth"])
    corner_seal = float(info.get("corner_seal") or 0.0)
    f_fill = float(np.clip(fill, 0.0, 1.0))
    if f_fill <= 1e-6:
        x0, y0 = _grid(w, h, nu, nv)
        half_d = np.zeros_like(y0)
        v = y0.copy()
        z = half_d
        x_pos = x0
        j_seal = 0
        y_seal = h
    else:
        top_band = min(
            0.18 * h,
            max(end, float(rules.zipper_top_mm) + 2.0) if info.get("zipper") else max(end, 10.0),
        )
        y_seal = max(low + 2.0, h - top_band)
        r_top = min(2.4, 0.25 * top_band)
        tear_y = h - float(rules.tear_from_top_mm)
        y_tear = tear_y if (info.get("tear_notch") and y_seal + 2.2 < tear_y < h - r_top - 1.5) else None
        y_col, j_seal = _flat_bottom_y_vals(h, y_seal, y_tear, r_top, nv)
        x_row = np.linspace(0.0, w, nu + 1)
        x0, y0 = np.meshgrid(x_row, y_col)
        # 顶封压合带轮廓：顶部微圆角 + 两侧 V 形撕口（仅在热封带内，不影响袋身印刷）
        edge_in = np.zeros_like(y_col)
        above_r = y_col > h - r_top
        if above_r.any():
            dy = np.clip((y_col[above_r] - (h - r_top)) / max(r_top, 1e-6), 0.0, 1.0)
            edge_in[above_r] = r_top * (1.0 - np.sqrt(np.maximum(1.0 - dy * dy, 0.0)))
        if y_tear is not None:
            dist_t = np.abs(y_col - y_tear)
            in_notch = dist_t < 1.35
            notch_in = np.where(in_notch, 2.0 * (1.0 - dist_t / 1.35), 0.0)
            edge_in = np.maximum(edge_in, notch_in)
        edge_in[j_seal:] = 0.0
        x_pos = edge_in[:, None] + (w - 2.0 * edge_in[:, None]) * (x0 / w)

        waist_frac = 0.43 + 0.12 * f_fill  # 默认 fill=0.7 → 0.514，下半段保持平直盒形
        y_waist = max(low + 0.18 * h, min(waist_frac * h, y_seal - 1.35 * g))
        u = np.clip((y0 - y_waist) / max(y_seal - y_waist, 1e-6), 0.0, 1.0)
        k_lo, k_hi = FLAT_WAIST_KNEE, FLAT_SEAL_BEVEL
        s = 1.0 / (1.0 - 0.5 * k_lo - 0.5 * k_hi)
        ramp = np.where(
            u < k_lo,
            1.0 - 0.5 * s * (u * u) / k_lo,
            np.where(
                u <= 1.0 - k_hi,
                1.0 - s * (u - 0.5 * k_lo),
                0.5 * s * ((1.0 - u) ** 2) / k_hi,
            ),
        )
        top_half = min(FLAT_TOP_HALF_MM, 0.2 * g)
        half_d = top_half + (g - top_half) * ramp
        # 顶封压合带（y >= y_seal）完全压平贴合，在 y_seal 处加一道极轻的横向热封压痕
        half_d[: j_seal + 1, :] = top_half
        # 底封边上方 3 mm 极轻收腰，凸显底部热封唇边立体感（底边 y=0 保持完整底深 g）
        bot_pinch = 0.45 * np.exp(-((y0 - 1.2) / 1.1) ** 2) * (y0 > 0.05) * (y0 < 3.6)
        half_d = np.maximum(top_half, half_d - bot_pinch)
        # 仅沿高度按统一深度曲线折算立起高度：每一行整条水平，顶封严格是一条直线、绝无中间下凹缺口
        ys, sd = y0[::-1, 0], half_d[::-1, 0]
        vs = _pull(ys, sd, axis=0, anchor=0)
        v = np.broadcast_to(vs[::-1, None], y0.shape).copy()
        # 正背腹部极轻微的充盈张力（四条立边、底封、顶封压合带均为 0）
        puff_amp = f_fill * min(FLAT_PUFF_K * g, 0.018 * w)
        ux = np.sin(np.pi * np.clip(x0 / w, 0.0, 1.0)) ** 0.85
        uy = np.sin(np.pi * np.clip((y0 - low) / max(y_seal - low, 1e-6), 0.0, 1.0)) ** 1.15
        puff = puff_amp * ux * uy * (1.0 - 0.5 * u)
        puff[: j_seal + 1, :] = 0.0
        # 顶封热合线处一道细微压合凹槽（0.10 mm），在自然光下呈现真实封口粘合线
        seal_groove = 0.10 * np.exp(-((y0 - (y_seal + 0.55)) / 0.65) ** 2)
        z = np.maximum(0.18, half_d + puff - seal_groove)

    nrows = y0.shape[0]
    front = np.stack([x_pos, -(EPS_MM + z), v], axis=-1)
    back = np.stack([x_pos, EPS_MM + z, v], axis=-1)[:, ::-1]
    fx = face_rect(dl, "front")[0]
    if info.get("seam") == "corner":
        bx = _panel_x0(dl, "back")
        sheets = [
            Sheet("front", "正面", 0, front, np.stack([fx + x0, y0], axis=-1)),
            Sheet("back", "背面", 1, back, np.stack([bx + x0, y0], axis=-1)),
        ]
    else:
        xb, xa = _panel_x0(dl, "back_b"), _panel_x0(dl, "back_a")
        m = nu // 2
        sheets = [
            Sheet("front", "正面", 0, front, np.stack([fx + x0, y0], axis=-1)),
            Sheet(
                "back",
                "背面",
                1,
                back[:, : m + 1],
                np.stack([xb + x0[:, : m + 1], y0[:, : m + 1]], axis=-1),
            ),
            Sheet(
                "back_a",
                "背面",
                1,
                back[:, m:],
                np.stack([xa + fin + x0[:, m:] - w / 2, y0[:, m:]], axis=-1),
            ),
        ]
        # 细窄平整的背中缝折线（贯通顶封带至底边，紧贴背面中线不遮盖正文）
        vis_w = min(fin * 0.32, FLAT_FIN_VIS_MM)
        kf = np.linspace(0.0, 1.0, 5)
        xs_back = w / 2 + kf * vis_w
        lift = 0.28 * (1.0 - kf) + 0.06
        pts = np.empty((nrows, kf.size, 3))
        for j in range(nrows):
            cols = w - xs_back
            pts[j, :, 0] = np.interp(cols, x0[j], x_pos[j])
            pts[j, :, 1] = EPS_MM + lift + np.interp(cols, x0[j], z[j])
            pts[j, :, 2] = v[j, 0]
        fin_flat = np.stack(
            np.broadcast_arrays(xb + w / 2 + kf[None, :] * vis_w, y0[:, :1]), axis=-1
        )
        sheets.append(Sheet("fin", "中缝", 3, pts, fin_flat))

    # 侧风琴：从底边到热封线 y_seal（下半段平直方正、上半段沿 q=0.5 锐利内折并收进顶封压合带内）
    ncols = FLAT_GUSSET_COLS if nu >= 12 else 6
    q = np.linspace(0.0, 1.0, ncols + 1)
    apex = 1.0 - np.abs(2.0 * q - 1.0)
    hd_body = half_d[j_seal:, 0]
    dd_edge = (EPS_MM + hd_body)[:, None]
    y_body = y0[j_seal:, :1]
    tuck = np.where(
        y_body > (y_waist if f_fill > 1e-6 else h),
        np.sqrt(np.maximum(g**2 - hd_body**2, 0.0))[:, None],
        0.0,
    )
    seal_inset = np.where(hd_body[:, None] < 2.0, 1.0 - 0.15 * apex[None, :], 1.0)
    for key, label, col, sign, pid in (
        ("side_a", "左侧风琴", 0, 1.0, "side_a"),
        ("side_b", "右侧风琴", nu, -1.0, "side_b"),
    ):
        ys_g = dd_edge * (1.0 - 2.0 * q[None, :]) * seal_inset
        if key == "side_b":
            ys_g = -ys_g
        px = x_pos[j_seal:, col][:, None] + sign * tuck * apex[None, :]
        pos = np.stack(np.broadcast_arrays(px, ys_g, v[j_seal:, col][:, None]), axis=-1)
        flat = np.stack(
            np.broadcast_arrays(_panel_x0(dl, pid) + q[None, :] * 2 * g, y0[j_seal:, :1]), axis=-1
        )
        sheets.append(
            Sheet(key, label, 4 if key == "side_a" else 5, pos, flat, crease_col=ncols // 2)
        )

    # 平底：完整矩形 w × depth，贴地 z = 0
    k_b = np.linspace(0.0, 1.0, BASE_ROWS + 1)[:, None, None]
    pos_b = front[-1][None] * (1 - k_b) + back[-1, ::-1][None] * k_b
    bx_bot = _panel_x0(dl, "bottom")
    flat_b = np.stack(np.broadcast_arrays(bx_bot + x0[-1][None, :], k_b[..., 0] * depth), axis=-1)
    sheets.append(Sheet("bottom", "底面", 2, pos_b, flat_b))

    # 顶封压合带的三条闭合薄封边（顶边 + 左侧热封边 + 右侧热封边，随微圆角与撕口闭合，绝不露中空缝）
    k_t = np.linspace(0.0, 1.0, 2)[:, None, None]
    pos_t = back[0, ::-1][None] * (1 - k_t) + front[0][None] * k_t
    flat_t = np.stack(
        np.broadcast_arrays(fx + x0[0][None, :], np.full((2, 1), max(0.0, h - 0.5))), axis=-1
    )
    sheets.append(Sheet("top_edge", "顶封", 8, pos_t, flat_t))
    if j_seal > 0:
        # 左侧顶封边：从 back 左边（back[:, -1]）到 front 左边（front[:, 0]），法向朝 -X
        pos_tl = np.stack([back[: j_seal + 1, -1], front[: j_seal + 1, 0]], axis=1)
        flat_tl = np.stack(
            [
                np.stack([np.full(j_seal + 1, fx + 0.5), y0[: j_seal + 1, 0]], axis=-1),
                np.stack([np.full(j_seal + 1, fx + 0.5), y0[: j_seal + 1, 0]], axis=-1),
            ],
            axis=1,
        )
        sheets.append(Sheet("top_side_a", "顶封", 8, pos_tl, flat_tl))
        # 右侧顶封边：从 front 右边（front[:, -1]）到 back 右边（back[:, 0]），法向朝 +X
        pos_tr = np.stack([front[: j_seal + 1, -1], back[: j_seal + 1, 0]], axis=1)
        flat_tr = np.stack(
            [
                np.stack([np.full(j_seal + 1, fx + w - 0.5), y0[: j_seal + 1, -1]], axis=-1),
                np.stack([np.full(j_seal + 1, fx + w - 0.5), y0[: j_seal + 1, -1]], axis=-1),
            ],
            axis=1,
        )
        sheets.append(Sheet("top_side_b", "顶封", 8, pos_tr, flat_tr))

    # 八边封物理压合热封棱边：4 条立角封边 + 4 条底边热封唇边（呈现真实粘合压边立体感）
    if f_fill > 1e-6:
        ft = FLAT_FLANGE_THICK_MM
        if corner_seal > 0:
            fw0 = min(corner_seal, 3.0) * 0.72
            ratio = np.clip((hd_body - top_half) / max(g - top_half, 1e-6), 0.0, 1.0)
            fw_arr = fw0 * (0.22 + 0.78 * ratio)
            fw_arr[0] = 0.0  # 在热封线 y_seal 处平滑收进平压顶带
            if fw_arr.size > 2:
                fw_arr[1] *= 0.45
            sa_x0, sb_x0 = _panel_x0(dl, "side_a"), _panel_x0(dl, "side_b")
            for ckey, root, out_d, fx_u in (
                ("corner_fl", front[j_seal:, 0], np.array([-0.36, -0.93, 0.0]), fx + 0.5),
                ("corner_fr", front[j_seal:, -1], np.array([0.36, -0.93, 0.0]), fx + w - 0.5),
                ("corner_bl", back[j_seal:, -1], np.array([-0.36, 0.93, 0.0]), sa_x0 + 0.5),
                ("corner_br", back[j_seal:, 0], np.array([0.36, 0.93, 0.0]), sb_x0 + 2 * g - 0.5),
            ):
                fl_uv = np.stack([np.full(root.shape[0], fx_u), y0[j_seal:, 0]], axis=-1)
                sheets += _seal_flange(ckey, "立边封边", 9, root, out_d, fw_arr, ft, fl_uv)

        # 四条底边热封唇边：贴地 z = 0..2*ft，向外轻探出 1.45 mm，与四条立边在底角衔接
        bw = 1.45
        z_lip = ft
        sa_x0, sb_x0 = _panel_x0(dl, "side_a"), _panel_x0(dl, "side_b")
        front_bot = front[-1].copy()
        front_bot[:, 2] = z_lip
        back_bot = back[-1, ::-1].copy()
        back_bot[:, 2] = z_lip
        side_a_bot = np.stack(
            [
                np.full(ncols + 1, x_pos[-1, 0]),
                (EPS_MM + half_d[-1, 0]) * (1.0 - 2.0 * q),
                np.full(ncols + 1, z_lip),
            ],
            axis=-1,
        )
        side_b_bot = np.stack(
            [
                np.full(ncols + 1, x_pos[-1, -1]),
                -(EPS_MM + half_d[-1, 0]) * (1.0 - 2.0 * q),
                np.full(ncols + 1, z_lip),
            ],
            axis=-1,
        )
        sheets += _seal_flange(
            "bot_front",
            "底封边",
            9,
            front_bot,
            np.array([0.0, -1.0, 0.0]),
            np.full(front_bot.shape[0], bw),
            ft,
            np.stack([fx + x0[-1], np.full(front_bot.shape[0], 0.5)], axis=-1),
        )
        sheets += _seal_flange(
            "bot_back",
            "底封边",
            9,
            back_bot,
            np.array([0.0, 1.0, 0.0]),
            np.full(back_bot.shape[0], bw),
            ft,
            np.stack([fx + x0[-1], np.full(back_bot.shape[0], 0.5)], axis=-1),
        )
        sheets += _seal_flange(
            "bot_side_a",
            "底封边",
            9,
            side_a_bot,
            np.array([-1.0, 0.0, 0.0]),
            np.full(side_a_bot.shape[0], bw),
            ft,
            np.stack([sa_x0 + q * 2 * g, np.full(side_a_bot.shape[0], 0.5)], axis=-1),
        )
        sheets += _seal_flange(
            "bot_side_b",
            "底封边",
            9,
            side_b_bot,
            np.array([1.0, 0.0, 0.0]),
            np.full(side_b_bot.shape[0], bw),
            ft,
            np.stack([sb_x0 + q * 2 * g, np.full(side_b_bot.shape[0], 0.5)], axis=-1),
        )

    if info.get("valve"):
        sheets += _valve(front, x0, y0, fx, info, 24 if nu >= 20 else 12)
    return sheets


def _backseal_look(
    dl: Dieline,
    info: dict[str, Any],
    fill: float,
    rules: PouchRules,
    nu: int,
    nv: int,
) -> list[Sheet]:
    """背封枕式袋（含侧风琴）效果图的自然饱满造型：上下压纹热封边平直全宽无凹口、袋身柔和微鼓。"""
    w, h = float(info["width"]), float(info["height"])
    end, fin, g = float(info["seal"]), float(info["fin"]), float(info.get("gusset") or 0.0)
    x0, y0 = _grid(w, h, nu, nv)
    f_fill = float(np.clip(fill, 0.0, 1.0))
    if f_fill <= 1e-6:
        half_d = np.zeros_like(y0)
        z = half_d
        x_pos = x0
        v = y0.copy()
    else:
        body_h = max(h - 2.0 * end, 1.0)
        # 精品修长轮廓：上下封口过渡段紧凑（~14 mm），保证底部净含量文字直立落在正面、绝不卷进圆鼓肚底
        span = min(max(10.0, 0.55 * g), 0.11 * body_h) if g > 0 else min(16.0, 0.12 * body_h)
        reach = np.minimum((y0 - end) / span, (h - end - y0) / span)
        # 侧厚克制修长（总厚约 0.22–0.24 × 袋宽，彻底告别胖面包/气球感）
        top_half = 0.22
        max_side_half = min(0.56 * g, 0.115 * w) if g > 0 else 0.0
        open_scale = float(np.clip(0.35 + 0.65 * f_fill, 0.0, 1.0))
        side_env = open_scale * max_side_half * (np.sin(np.pi / 2.0 * np.clip(reach, 0.0, 1.0)) ** 0.72)
        half_d = np.where((y0 >= h - end) | (y0 <= end), top_half, np.maximum(top_half, side_env))
        # 正背表面极轻张力微鼓（有侧风琴 ~1.8 mm、无侧风琴枕袋 ~5.5 mm），画面平整挺括
        u_y = np.clip((y0 - end) / body_h, 0.0, 1.0)
        u_x = np.clip(x0 / w, 0.0, 1.0)
        puff_scale = 0.08 if g > 0 else 0.24
        puff_amp = f_fill * rules.puff_k * puff_scale * min(w, body_h)
        puff = puff_amp * (np.sin(np.pi * u_x) ** 0.80) * (np.sin(np.pi * u_y) ** 0.85)
        puff = np.where((y0 >= h - end) | (y0 <= end), 0.0, puff)
        z = half_d + puff
        # 统一沿高度折算立起高度 → 顶边、底边严格水平直线（绝无 U 形缺口）
        ys, sd = y0[::-1, 0], (half_d[::-1, 0] + 0.25 * puff[::-1, nu // 2])
        vs = _pull(ys, sd, axis=0, anchor=0)
        v = np.broadcast_to(vs[::-1, None], y0.shape).copy()
        # 上下热封保持全宽 w，腰部仅极轻收腰 1.5% 保持挺括修长
        waist_in = 0.015 * f_fill * w * (np.sin(np.pi * u_y) ** 0.9)
        waist_in = np.where((y0 >= h - end) | (y0 <= end), 0.0, waist_in)
        x_pos = waist_in + (w - 2.0 * waist_in) * (x0 / w)

    front = np.stack([x_pos, -(EPS_MM + z), v], axis=-1)
    back = np.stack([x_pos, EPS_MM + z, v], axis=-1)[:, ::-1]
    fx = face_rect(dl, "front")[0]
    if info.get("seam") == "corner":
        bx = _panel_x0(dl, "back")
        sheets = [
            Sheet("front", "正面", 0, front, np.stack([fx + x0, y0], axis=-1)),
            Sheet("back", "背面", 1, back, np.stack([bx + x0, y0], axis=-1)),
        ]
    else:
        xb, xa = _panel_x0(dl, "back_b"), _panel_x0(dl, "back_a")
        m = nu // 2
        sheets = [
            Sheet("front", "正面", 0, front, np.stack([fx + x0, y0], axis=-1)),
            Sheet(
                "back",
                "背面",
                1,
                back[:, : m + 1],
                np.stack([xb + x0[:, : m + 1], y0[:, : m + 1]], axis=-1),
            ),
            Sheet(
                "back_a",
                "背面",
                1,
                back[:, m:],
                np.stack([xa + fin + x0[:, m:] - w / 2, y0[:, m:]], axis=-1),
            ),
        ]
        # 居中背封折边：紧贴背面中线、不遮挡背面右侧排版
        vis_w = min(fin * 0.45, 4.0)
        kf = np.linspace(0.0, 1.0, 5)
        xs_back = w / 2 + kf * vis_w
        lift = 0.30 * (1.0 - kf) + 0.06
        pts = np.empty((nv + 1, kf.size, 3))
        for j in range(nv + 1):
            cols = w - xs_back
            pts[j, :, 0] = np.interp(cols, x0[j], x_pos[j])
            pts[j, :, 1] = EPS_MM + lift + np.interp(cols, x0[j], z[j])
            pts[j, :, 2] = v[j, 0]
        fin_flat = np.stack(
            np.broadcast_arrays(xb + w / 2 + kf[None, :] * vis_w, y0[:, :1]), axis=-1
        )
        sheets.append(Sheet("fin", "中缝", 3, pts, fin_flat))

    if g > 0:
        ncols = FLAT_GUSSET_COLS if nu >= 12 else 6
        q = np.linspace(0.0, 1.0, ncols + 1)
        apex = 1.0 - np.abs(2.0 * q - 1.0)
        dd_edge = (EPS_MM + half_d[:, 0])[:, None]
        # 视觉浅 M 折：控制内折深度在精致浅折（<= 0.26 * g ≈ 6.5 mm），既显风琴折痕又清晰展露侧面插画
        tuck_raw = np.sqrt(np.maximum(g**2 - half_d[:, 0] ** 2, 0.0))
        tuck_cap = np.where((y0[:, 0] >= h - end) | (y0[:, 0] <= end), 0.25 * g, 0.26 * g)
        tuck = np.minimum(tuck_raw, tuck_cap)[:, None]
        seal_inset = np.where(half_d[:, :1] < 2.0, 1.0 - 0.15 * apex[None, :], 1.0)
        for key, label, col, sign, pid in (
            ("side_a", "左侧风琴", 0, 1.0, "side_a"),
            ("side_b", "右侧风琴", nu, -1.0, "side_b"),
        ):
            ys_g = dd_edge * (1.0 - 2.0 * q[None, :]) * seal_inset
            if key == "side_b":
                ys_g = -ys_g
            px = x_pos[:, col][:, None] + sign * tuck * apex[None, :]
            pos = np.stack(np.broadcast_arrays(px, ys_g, v[:, col][:, None]), axis=-1)
            flat = np.stack(
                np.broadcast_arrays(_panel_x0(dl, pid) + q[None, :] * 2 * g, y0[:, :1]), axis=-1
            )
            sheets.append(
                Sheet(key, label, 4 if key == "side_a" else 5, pos, flat, crease_col=ncols // 2)
            )

    # 顶底两条闭合薄封边
    k_t = np.linspace(0.0, 1.0, 2)[:, None, None]
    pos_t = back[0, ::-1][None] * (1 - k_t) + front[0][None] * k_t
    flat_t = np.stack(
        np.broadcast_arrays(fx + x0[0][None, :], np.full((2, 1), max(0.0, h - 0.5))), axis=-1
    )
    sheets.append(Sheet("top_edge", "顶封", 8, pos_t, flat_t))
    pos_b = front[-1][None] * (1 - k_t) + back[-1, ::-1][None] * k_t
    flat_b = np.stack(np.broadcast_arrays(fx + x0[-1][None, :], np.full((2, 1), 0.5)), axis=-1)
    sheets.append(Sheet("bot_edge", "底封", 8, pos_b, flat_b))
    return sheets


def _backseal(
    dl: Dieline,
    info: dict[str, Any],
    fill: float,
    rules: PouchRules,
    nu: int,
    nv: int,
    open_gusset: bool = True,
    look: bool = False,
) -> list[Sheet]:
    flat_bottom = info["kind"] == "pouch_flat_bottom"
    if flat_bottom and look and open_gusset:
        return _flat_bottom_look(dl, info, fill, rules, nu, nv)
    if not flat_bottom and look and open_gusset:
        return _backseal_look(dl, info, fill, rules, nu, nv)
    w, h = float(info["width"]), float(info["height"])
    end, fin, g = float(info["seal"]), float(info["fin"]), float(info.get("gusset") or 0.0)
    low = float(info["bottom_seal"]) if flat_bottom else end  # 下沿封宽
    x0, y0 = _grid(w, h, nu, nv)
    b = _bump((y0 - low) / (h - end - low))
    t = fill * rules.puff_k * min(w, h - end - low)
    # 侧风琴撑开的半深（没有风琴为 0）：离上下封 GUSSET_REACH 个褶深的范围里撑开（风琴的三角折角），中间一样深。
    # 平底袋：底片把下面撑到整个底深（半深 = 风琴面宽的一半），只有顶上折进去
    span = max(GUSSET_REACH * g, 1e-9)
    if flat_bottom:
        side = g * np.sin(np.pi / 2 * np.clip((h - end - y0) / span, 0.0, 1.0))
    else:
        reach = np.minimum((y0 - end) / span, (h - end - y0) / span)
        side = fill * rules.base_k * g * np.sin(np.pi / 2 * np.clip(reach, 0.0, 1.0))
    bulge = t * _bump(x0 / w) * b
    # 风琴撑开只让正 / 背面整片斜出去（沿高度方向的柱面，可展、膜不变形）：先按它沿高度量出一条
    # 基准线 (高, 外移)；鼓起再往外加，按鼓起各自收进来的弧长到基准线上取位置。
    # 风琴三角折角处正面和鼓起的耦合不算进变形量（实物上折进去的是风琴，见 strain_map）
    if not open_gusset:
        side = np.zeros_like(side)
    ys, sd = y0[::-1, 0], side[::-1, 0]  # 从下往上
    vs = _pull(ys, sd, axis=0, anchor=0 if flat_bottom else ys.size // 2)  # 平底袋立在底上
    eta = _pull(y0, bulge, axis=0, anchor=nv if flat_bottom else nv // 2)
    v = np.interp(eta, ys, vs)
    z = np.interp(eta, ys, sd) + bulge
    x = _pull(x0, bulge, axis=1, anchor=nu // 2)
    front = np.stack([x, -(EPS_MM + z), v], axis=-1)
    back = np.stack([x, EPS_MM + z, v], axis=-1)[:, ::-1]
    fx = face_rect(dl, "front")[0]
    if (
        info.get("seam") == "corner"
    ):  # 四边封 / 八边封：背面一整片，接缝在正面左角（不画那条小封边）
        bx = _panel_x0(dl, "back")
        sheets = [
            Sheet("front", "正面", 0, front, np.stack([fx + x0, y0], axis=-1)),
            Sheet("back", "背面", 1, back, np.stack([bx + x0, y0], axis=-1)),
        ]
    else:
        # 背面：左半是 back_b（紧挨正面右边的折边），右半是 back_a；两边各去掉中缝封那一条。
        # 两半在刀版上不相连，分成两张（中缝那列点两张都有）
        xb, xa = _panel_x0(dl, "back_b"), _panel_x0(dl, "back_a")
        m = nu // 2
        sheets = [
            Sheet("front", "正面", 0, front, np.stack([fx + x0, y0], axis=-1)),
            Sheet("back", "背面", 1, back[:, : m + 1], np.stack([xb + x0[:, : m + 1], y0[:, : m + 1]], axis=-1)),
            Sheet("back_a", "背面", 1, back[:, m:],
                  np.stack([xa + fin + x0[:, m:] - w / 2, y0[:, m:]], axis=-1)),
        ]  # fmt: skip
        # 中缝：两层封在一起，倒向 back_a 那边贴在背面上；露在外面的是 back_b 那条的印刷面
        kf = np.linspace(0.0, 1.0, 5)
        xs_back = w / 2 + kf * fin  # 背面参数（从背后看从左到右）
        pts = np.empty((nv + 1, kf.size, 3))
        for j in range(nv + 1):
            cols = w - xs_back  # 背面参数 ξ 对应正面网格的 x = w − ξ
            pts[j, :, 0] = np.interp(cols, x0[j], x[j])
            pts[j, :, 1] = EPS_MM + FIN_GAP_MM + np.interp(cols, x0[j], z[j])
            pts[j, :, 2] = np.interp(cols, x0[j], v[j])
        fin_flat = np.stack(np.broadcast_arrays(xb + w / 2 + kf[None, :] * fin, y0[:, :1]), axis=-1)
        sheets.append(Sheet("fin", "中缝", 3, pts, fin_flat))
    if g > 0:
        q = np.linspace(0.0, 1.0, 9 if nu >= 20 else 5)  # 工作台粗网格少切几格
        apex = 1 - np.abs(2 * q - 1)
        for key, label, col, sign, pid in (("side_a", "左侧风琴", 0, 1.0, "side_a"),
                                           ("side_b", "右侧风琴", nu, -1.0, "side_b")):  # fmt: skip
            dd = (EPS_MM + z[:, col])[:, None]
            tuck = np.sqrt(np.maximum(g**2 - dd**2, 0.0))  # 风琴中间那道折往里收
            # side_a 从外面（左边）看：左边是背面那条边；side_b 从右边看：左边是正面那条边
            ys = dd * (1 - 2 * q[None, :]) if key == "side_a" else -dd * (1 - 2 * q[None, :])
            px = x[:, col][:, None] + sign * tuck * apex[None, :]
            pos = np.stack(np.broadcast_arrays(px, ys, v[:, col][:, None]), axis=-1)
            flat = np.stack(
                np.broadcast_arrays(_panel_x0(dl, pid) + q[None, :] * 2 * g, y0[:, :1]), axis=-1
            )
            sheets.append(Sheet(key, label, 4 if key == "side_a" else 5, pos, flat))
    if flat_bottom:
        depth = float(info["depth"])
        k = np.linspace(0.0, 1.0, BASE_ROWS + 1)[:, None, None]  # 从正面那边到背面那边
        pos = front[-1][None] * (1 - k) + back[-1, ::-1][None] * k
        bx = _panel_x0(dl, "bottom")
        flat = np.stack(np.broadcast_arrays(bx + x0[-1][None, :], k[..., 0] * depth), axis=-1)
        sheets.append(Sheet("bottom", "底面", 2, pos, flat))
        if info.get("valve"):
            sheets += _valve(front, x0, y0, fx, info, 24 if nu >= 20 else 12)
    return sheets


VALVE_RGB = ((78, 78, 82), (156, 158, 162))  # 外圈、中间


def _valve(
    front: np.ndarray,
    x0: np.ndarray,
    y0: np.ndarray,
    fx: float,
    info: dict[str, Any],
    segments: int = 24,
) -> list[Sheet]:
    """排气阀：贴在正面上的一个小圆片（外圈深、中间浅），略高出膜面。"""
    vx, vy = float(info["valve"][0]) - fx, float(info["valve"][1])
    r = float(info["valve_r"])
    nv, nu = front.shape[0] - 1, front.shape[1] - 1
    w, h = float(x0[0, -1]), float(y0[0, 0])
    fi, fj = vx / w * nu, (h - vy) / h * nv
    i, j = min(int(fi), nu - 1), min(int(fj), nv - 1)
    a, c = fi - i, fj - j
    p = (front[j, i] * (1 - a) * (1 - c) + front[j, i + 1] * a * (1 - c)
         + front[j + 1, i] * (1 - a) * c + front[j + 1, i + 1] * a * c)  # fmt: skip
    ex = front[j, i + 1] - front[j, i]
    ez = front[j, i] - front[j + 1, i]
    n = np.cross(-ez, ex)  # 同 Face 法向：cross(向下, 向右)
    n, ex = n / np.linalg.norm(n), ex / np.linalg.norm(ex)
    ez = np.cross(ex, n)  # 面内向上
    ez = -ez if ez[2] < 0 else ez
    theta = np.linspace(0.0, 2 * np.pi, segments + 1)
    out = []
    for key, (r0, r1), lift, rgb in (("valve_ring", (0.55 * r, r), 0.8, VALVE_RGB[0]),
                                     ("valve_cap", (0.0, 0.55 * r), 1.2, VALVE_RGB[1])):  # fmt: skip
        rr = np.linspace(r1, r0, 3)[:, None, None]  # 行：外 → 里
        dirs = np.cos(theta)[None, :, None] * ex + np.sin(theta)[None, :, None] * ez
        pos = p + n * lift + rr * dirs
        tl, tr, bl = pos[0, 0], pos[0, 1], pos[1, 0]
        if np.cross(bl - tl, tr - tl) @ n < 0:
            pos = pos[:, ::-1]
        out.append(Sheet(key, "排气阀", 6, pos, None, rgb))
    return out


# ---------------------------------------------------------------------------
# 变形量（PO05）
# ---------------------------------------------------------------------------


def strain(sheet: Sheet) -> tuple[np.ndarray, np.ndarray]:
    """每格膜要变形多少（主伸长偏离 1 的最大值），和格子中心在刀版上的位置 (行, 列, 2)。"""
    assert sheet.flat is not None
    p, f = sheet.pos, sheet.flat
    fx = np.linalg.norm(f[:-1, 1:] - f[:-1, :-1], axis=-1)
    fy = np.linalg.norm(f[1:, :-1] - f[:-1, :-1], axis=-1)
    ex = (p[:-1, 1:] - p[:-1, :-1]) / np.maximum(fx, 1e-9)[..., None]
    ey = (p[1:, :-1] - p[:-1, :-1]) / np.maximum(fy, 1e-9)[..., None]
    g11, g22, g12 = (ex * ex).sum(-1), (ey * ey).sum(-1), (ex * ey).sum(-1)
    half, det = (g11 + g22) / 2, g11 * g22 - g12**2
    root = np.sqrt(np.maximum(half**2 - det, 0.0))
    lmax, lmin = np.sqrt(half + root), np.sqrt(np.maximum(half - root, 0.0))
    centre = (f[:-1, :-1] + f[:-1, 1:] + f[1:, :-1] + f[1:, 1:]) / 4
    return np.maximum(lmax - 1, 1 - lmin), centre


def strain_map(dl: Dieline, fill: float, rules: PouchRules) -> list[tuple[np.ndarray, np.ndarray]]:
    """印刷的各张膜：(变形量, 格子中心)；网格约 STRAIN_STEP_MM。"""
    info = dl.style_meta["pouch"]
    w, h = float(info["width"]), float(info["height"])
    grid = (max(8, math.ceil(w / STRAIN_STEP_MM)), max(8, math.ceil(h / STRAIN_STEP_MM)))
    full = filled_sheets(dl, fill, rules, grid)
    # 正 / 背面按风琴不撑开算：风琴撑开时正面整片斜出去（可展），近似模型里它和鼓起的耦合是假的变形；
    # 风琴本身（side_a / side_b）照撑开算，三角折角处的变形在那里
    flat_faces = {s.key: s for s in filled_sheets(dl, fill, rules, grid, open_gusset=False)}
    faces = ("front", "back", "back_a", "fin")
    sheets = [flat_faces[s.key] if s.key in faces else s for s in full]
    return [strain(s) for s in sheets if s.flat is not None]


# ---------------------------------------------------------------------------
# 效果图
# ---------------------------------------------------------------------------


def _shade(n: np.ndarray) -> np.ndarray:
    def unit(v: tuple[float, float, float]) -> np.ndarray:
        a = np.array(v, dtype=np.float64)
        return np.asarray(a / np.linalg.norm(a))

    key = np.maximum(0.0, n @ unit(KEY_LIGHT))
    fill = np.maximum(0.0, n @ unit(FILL_LIGHT))
    return np.asarray(np.minimum(1.0, AMBIENT + KEY_WEIGHT * key + FILL_WEIGHT * fill))


def _vertex_normals(p: np.ndarray) -> np.ndarray:
    du = np.gradient(p, axis=1)
    dv = np.gradient(p, axis=0)
    n = np.cross(dv, du)
    return np.asarray(n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12))


def _sheet_subgrids(
    sheet: Sheet,
) -> list[tuple[np.ndarray, np.ndarray | None, np.ndarray]]:
    """按锐折列切分单张膜并返回 (pos, flat, vertex_normals)，保证内折风琴折痕锐利不糊。"""
    c = sheet.crease_col
    if c is not None and 0 < c < sheet.pos.shape[1] - 1:
        parts = [
            (sheet.pos[:, : c + 1], sheet.flat[:, : c + 1] if sheet.flat is not None else None),
            (sheet.pos[:, c:], sheet.flat[:, c:] if sheet.flat is not None else None),
        ]
    else:
        parts = [(sheet.pos, sheet.flat)]
    return [(pos, flat, _vertex_normals(pos)) for pos, flat in parts]


def _vec(c: np.ndarray) -> Vec3:
    return (float(c[0]), float(c[1]), float(c[2]))


def _tri_face(
    a: np.ndarray, b: np.ndarray, c: np.ndarray
) -> tuple[tuple[Vec3, Vec3, Vec3, Vec3], np.ndarray, np.ndarray, np.ndarray, float, float]:
    """三角形 (a, b, c)（cross(c − a, b − a) 朝外）在它平面里的包围矩形：renderer 只画矩形面。

    返回 (四角 左上 / 右上 / 右下 / 左下, 外法向, 矩形左上角, 三个顶点在矩形 (e1, e2) 坐标里的位置, 宽, 高)。"""
    e1 = (b - a) / np.linalg.norm(b - a)
    side = c - a
    e2 = side - (side @ e1) * e1
    e2 = e2 / np.linalg.norm(e2)
    rel = np.stack([a, b, c]) - a
    uv = np.stack([rel @ e1, rel @ e2], axis=1)
    lo, hi = uv.min(axis=0), uv.max(axis=0)
    origin = a + lo[0] * e1 + lo[1] * e2
    w, h = float(hi[0] - lo[0]), float(hi[1] - lo[1])
    du, dv = w * e1, h * e2
    n = np.cross(dv, du)
    n = n / np.linalg.norm(n)
    corners = (_vec(origin), _vec(origin + du), _vec(origin + du + dv), _vec(origin + dv))
    return corners, n, origin, uv - lo, w, h


def _bary(uv: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """矩形坐标 (x, y) 处对三角形三个顶点的重心坐标 (…, 3)。"""
    (x1, y1), (x2, y2), (x3, y3) = uv
    det = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    l1 = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / det
    l2 = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / det
    return np.stack([l1, l2, 1 - l1 - l2], axis=-1)


def filled_scene(dl: Dieline, art: Image.Image, mapping: _Map, fill: float, rules: PouchRules,
                 grid: tuple[int, int] = GRID, bake_shading: bool = True, film: str | None = None) -> tuple[BoxModel, dict[str, Image.Image]]:  # fmt: skip
    """装满的袋子：每格两个三角形，各用一张矩形小平面 + 三角形以外透明的小贴图。bake_shading：
    把格内的光滑明暗烘进贴图（静态图用；工作台自己打光，不烘）。"""
    sheets = filled_sheets(dl, fill, rules, grid, look=True)
    for sh in sheets:
        if sh.key == "base":  # 自立袋的底不印刷，按膜的本色
            sh.rgb = FILM_RGB.get(film or "white", FILM_RGB["white"])
    src = np.asarray(crimp_art(art, mapping, dl).convert("RGBA"))
    ih, iw = src.shape[:2]
    faces: list[Face] = []
    tex: dict[str, Image.Image] = {}
    groups: list[int] = []
    pad_mm = 1.5 / TEX_PX_PER_MM  # 三角形边往外多留一点，相邻两片之间不漏缝
    for sheet in sheets:
        for part_idx, (p, f, vn) in enumerate(_sheet_subgrids(sheet)):
            rows, cols = p.shape[0] - 1, p.shape[1] - 1
            for j in range(rows):
                for i in range(cols):
                    # 左上半 (左上, 右上, 左下)、右下半 (右下, 左下, 右上)：从外面看都是同一个转向
                    for half, idx in enumerate((((j, i), (j, i + 1), (j + 1, i)),
                                                ((j + 1, i + 1), (j + 1, i), (j, i + 1)))):  # fmt: skip
                        pa, pb, pc = (p[k] for k in idx)
                        if np.linalg.norm(np.cross(pc - pa, pb - pa)) < 1e-9:
                            continue
                        corners, n, _origin, uv, w, h = _tri_face(pa, pb, pc)
                        tw = max(3, math.ceil(w * TEX_PX_PER_MM))
                        th = max(3, math.ceil(h * TEX_PX_PER_MM))
                        xs, ys = np.meshgrid(
                            (np.arange(tw) + 0.5) / tw * w, (np.arange(th) + 0.5) / th * h
                        )
                        lam = _bary(uv, xs, ys)
                        # 每个顶点的重心坐标允许负到 −pad / 该顶点到对边的高
                        area2 = abs(
                            (uv[1, 0] - uv[0, 0]) * (uv[2, 1] - uv[0, 1])
                            - (uv[2, 0] - uv[0, 0]) * (uv[1, 1] - uv[0, 1])
                        )
                        edges = [
                            np.linalg.norm(uv[(k + 1) % 3] - uv[(k + 2) % 3]) for k in range(3)
                        ]
                        tol = np.array([pad_mm * e / max(area2, 1e-12) for e in edges])
                        keep = (lam >= -tol).all(axis=-1)
                        lam_c = np.clip(lam, 0.0, None)
                        lam_c = lam_c / lam_c.sum(axis=-1, keepdims=True)
                        if f is None:
                            arr = np.empty((th, tw, 4), dtype=np.float32)
                            arr[..., :3] = sheet.rgb
                            arr[..., 3] = 255
                        else:
                            fa, fb, fc = (f[k] for k in idx)
                            xy = lam_c[..., :1] * fa + lam_c[..., 1:2] * fb + lam_c[..., 2:] * fc
                            px = np.clip(
                                ((xy[..., 0] - mapping.x0) * mapping.s).astype(np.int64), 0, iw - 1
                            )
                            py = np.clip(
                                ((mapping.y1 - xy[..., 1]) * mapping.s).astype(np.int64), 0, ih - 1
                            )
                            arr = src[py, px].astype(np.float32)
                        arr[..., 3] = np.where(keep, arr[..., 3], 0)
                        if bake_shading:  # 格内光滑明暗 / 整片平面明暗
                            na, nb, nc = (vn[k] for k in idx)
                            nn = lam_c[..., :1] * na + lam_c[..., 1:2] * nb + lam_c[..., 2:] * nc
                            nn = nn / np.maximum(np.linalg.norm(nn, axis=-1, keepdims=True), 1e-12)
                            k = _shade(nn) / max(float(_shade(n[None])[0]), 1e-6)
                            arr[..., :3] = np.clip(arr[..., :3] * k[..., None], 0, 255)
                        key = (
                            f"{sheet.key}_{j:02d}_{i:02d}_{half}"
                            if part_idx == 0 and sheet.crease_col is None
                            else f"{sheet.key}_{part_idx}_{j:02d}_{i:02d}_{half}"
                        )
                        faces.append(
                            Face(key, sheet.key, sheet.label, _vec(n), (0, 0, 0, 0), corners)
                        )
                        tex[key] = Image.fromarray(arr.astype(np.uint8), "RGBA")
                        groups.append(sheet.group)
    hi = np.max([s.pos.reshape(-1, 3).max(axis=0) for s in sheets], axis=0)
    box = BoxModel(x=float(hi[0]), y=float(hi[1]), z=float(hi[2]), faces=faces)
    box.edge_groups = groups
    return box, tex


def pouch_mesh_data(
    dl: Dieline,
    art: Image.Image,
    mapping: _Map,
    fill: float,
    rules: PouchRules,
    grid: tuple[int, int] = WEBGL_GRID,
    film: str | None = None,
    material_rgb: list[int] | None = None,
) -> tuple[dict[str, Any], Image.Image]:
    """工作台 3D 用的光滑顶点法向网格 + 整张刀版贴图（替代几百张平面三角小贴图）。"""
    sheets = filled_sheets(dl, fill, rules, grid, look=True)
    for sh in sheets:
        if sh.key == "base":
            sh.rgb = FILM_RGB.get(film or "white", FILM_RGB["white"])
    atlas = crimp_art(art, mapping, dl).convert("RGBA")
    iw, ih = atlas.size
    meshes: list[dict[str, Any]] = []
    for sheet in sheets:
        for part_idx, (p, f, vn) in enumerate(_sheet_subgrids(sheet)):
            nrows, ncols = p.shape[0], p.shape[1]
            if f is not None:
                u = np.clip((f[..., 0] - mapping.x0) * mapping.s / iw, 0.0, 1.0)
                v = np.clip((mapping.y1 - f[..., 1]) * mapping.s / ih, 0.0, 1.0)
            else:
                u = np.zeros((nrows, ncols), dtype=np.float64)
                v = np.zeros((nrows, ncols), dtype=np.float64)
            verts: list[float] = []
            for j in range(nrows):
                for i in range(ncols):
                    px, py, pz = p[j, i]
                    nx, ny, nz = vn[j, i]
                    verts.extend(
                        (
                            round(float(px), 3),
                            round(float(py), 3),
                            round(float(pz), 3),
                            round(float(u[j, i]), 5),
                            round(float(v[j, i]), 5),
                            round(float(nx), 4),
                            round(float(ny), 4),
                            round(float(nz), 4),
                        )
                    )
            indices: list[int] = []
            for j in range(nrows - 1):
                for i in range(ncols - 1):
                    v00 = j * ncols + i
                    v01 = j * ncols + (i + 1)
                    v10 = (j + 1) * ncols + i
                    v11 = (j + 1) * ncols + (i + 1)
                    # CCW 外朝向：cross(v10 - v00, v01 - v00) = cross(dv, du) = +n
                    for a, b, c in ((v00, v10, v01), (v11, v01, v10)):
                        pa, pb, pc = p[a // ncols, a % ncols], p[b // ncols, b % ncols], p[c // ncols, c % ncols]
                        if np.linalg.norm(np.cross(pb - pa, pc - pa)) >= 1e-9:
                            indices.extend((a, b, c))
            if not indices:
                continue
            item: dict[str, Any] = {
                "key": sheet.key if part_idx == 0 and sheet.crease_col is None else f"{sheet.key}_{part_idx}",
                "label": sheet.label,
                "textured": f is not None,
                "vertices": verts,
                "indices": indices,
            }
            if f is None:
                item["rgb"] = list(sheet.rgb)
            if sheet.key.startswith(("valve_", "spout_")):
                item["material"] = [110, 0, 95]
            meshes.append(item)

    all_pts = np.concatenate([s.pos.reshape(-1, 3) for s in sheets], axis=0)
    hi = all_pts.max(axis=0)
    low_pts = all_pts[all_pts[:, 2] <= 3.0]
    if low_pts.size == 0:
        low_pts = all_pts
    fx0, fy0 = low_pts[:, 0].min(), low_pts[:, 1].min()
    fx1, fy1 = low_pts[:, 0].max(), low_pts[:, 1].max()
    state: dict[str, Any] = {
        "size": [round(float(hi[0]), 3), round(float(hi[1]), 3), round(float(hi[2]), 3)],
        "foot": [
            round(float(fx0), 3),
            round(float(fy0), 3),
            round(float(max(fx1 - fx0, 1.0)), 3),
            round(float(max(fy1 - fy0, 1.0)), 3),
        ],
        "faces": [],
        "meshes": meshes,
    }
    if material_rgb is not None:
        state["material"] = list(material_rgb)
    return state, atlas


__all__ = [
    "WEBGL_GRID",
    "filled_scene",
    "filled_sheets",
    "pouch_fill",
    "pouch_mesh_data",
    "strain",
    "strain_map",
]
