"""原生分层 Adobe Illustrator（.ai，AI 8.0 规范）导出测试（闭源引擎）。"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from typer.testing import CliRunner

from pacxio.cli import app
from pacxio.model.job import Job

pytestmark = pytest.mark.pro

runner = CliRunner()


def _cli(*args: str) -> tuple[int, dict]:
    res = runner.invoke(app, [*args, "--json"])
    return res.exit_code, json.loads(res.output)


def _parse_ai_layers(raw: bytes) -> list[tuple[str, int, int, bytes]]:
    """从 AI 8.0 字节流中提取所有顶层（按文件内自底向上顺序）：(name, enabled, printing, body)。"""
    pat = re.compile(
        rb"%AI5_BeginLayer\n"
        rb"(\d+) (\d+) (\d+) (\d+) \d+ \d+ \d+ \d+ \d+ \d+ Lb\n"
        rb"\(([^)]+)\) Ln\n"
        rb"(.*?)"
        rb"LB\n%AI5_EndLayer--\n",
        re.DOTALL,
    )
    out: list[tuple[str, int, int, bytes]] = []
    for m in pat.finditer(raw):
        enabled = int(m.group(3))
        printing = int(m.group(4))
        name = m.group(5).decode("ascii")
        out.append((name, enabled, printing, m.group(6)))
    return out


def test_export_ai_layers_spots_locks_and_underlay_order(tmp_path: Path) -> None:
    """导出 --formats ai：验证图层分层顺序（白墨托底在图文下方、烫金在上方、刀线锁定、标注不打印）、命名专色、叠印与无字体。"""
    job = tmp_path / "layered_box"
    code, out = _cli("job", "init", str(job), "--style", "rte", "--L", "80", "--W", "50", "--H", "140")
    assert code == 0, out

    # 纯色背景 + 矢量标 + 烫金 + 白墨打底
    logo = job / "logo.svg"
    logo.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<path fill="#C89B3C" fill-rule="evenodd" '
        'd="M10,10 H90 V90 H10 Z M30,30 V70 H70 V30 Z"/>'
        "</svg>",
        encoding="utf-8",
    )
    assert _cli("art", "add", str(job), "--kind", "fill", "--color", "5,10,15,0")[0] == 0
    assert (
        _cli(
            "art", "add", str(job), "--kind", "vector", "--source", "logo.svg",
            "--panel", "front", "--box", "20,40,40,40",
        )[0]
        == 0
    )
    assert (
        _cli(
            "finish", "add", str(job), "--id", "f-white", "--type", "white", "--source", str(logo),
            "--panel", "front", "--box", "20,15,40,35",
        )[0]
        == 0
    )
    assert (
        _cli(
            "finish", "add", str(job), "--id", "f-gold", "--type", "foil_gold", "--source", str(logo),
            "--panel", "front", "--box", "20,85,40,35",
        )[0]
        == 0
    )

    code, out = _cli("export", str(job), "--formats", "ai")
    assert code == 0, out
    pack = Path(out["data"]["pack_dir"])
    ai_path = pack / f"{Job.load(job).job_id}_production.ai"
    assert ai_path.is_file()
    raw = ai_path.read_bytes()

    # 文件头与专色声明
    assert raw.startswith(b"%!PS-Adobe-3.0\n%%Creator: Adobe Illustrator(R) 8.0\n")
    assert b"%AI5_FileFormat 4.0\n" in raw
    assert b"%AI5_RulerUnits: 1\n" in raw
    assert b"%%DocumentProcessColors: Cyan Magenta Yellow Black\n" in raw
    for spot in (b"(Dieline_Cut)", b"(Dieline_Crease)", b"(Foil_Gold)", b"(White_Ink)", b"(Info_Annotation)"):
        assert spot in raw, spot
    assert b"%%BeginFont" not in raw and b"/Font " not in raw

    # 图层顺序（自底向上）与锁定/打印标记
    layers = _parse_ai_layers(raw)
    names = [name for name, _, _, _ in layers]
    assert names[0] == "Background"
    assert "Finish_White_Ink" in names
    assert "Artwork_Vectors" in names
    assert "Finish_Foil_Gold" in names
    assert names.index("Background") < names.index("Finish_White_Ink") < names.index("Artwork_Vectors")
    assert names.index("Artwork_Vectors") < names.index("Finish_Foil_Gold") < names.index("Dieline_Crease")
    assert names.index("Dieline_Crease") < names.index("Dieline_Cut") < names.index("Annotations")

    by_name = {name: (enabled, printing, body) for name, enabled, printing, body in layers}
    # 图文与工艺层可编辑、可打印
    assert by_name["Background"][:2] == (1, 1)
    assert by_name["Artwork_Vectors"][:2] == (1, 1)
    assert by_name["Finish_White_Ink"][:2] == (1, 1)
    assert by_name["Finish_Foil_Gold"][:2] == (1, 1)
    # 刀模线默认锁定且可打印；标注默认锁定且不打印
    assert by_name["Dieline_Crease"][:2] == (0, 1)
    assert by_name["Dieline_Cut"][:2] == (0, 1)
    assert by_name["Annotations"][:2] == (0, 0)

    # 镂空矢量必须写出复合路径 *u ... *U 与叠印专色 0 x / 0 X
    assert b"*u\n" in by_name["Artwork_Vectors"][2] and b"*U\n" in by_name["Artwork_Vectors"][2]
    assert b"1 O\n" in by_name["Finish_Foil_Gold"][2] and b"(Foil_Gold) 0 x\n" in by_name["Finish_Foil_Gold"][2]
    assert b"1 R\n" in by_name["Dieline_Cut"][2] and b"(Dieline_Cut) 0 X\n" in by_name["Dieline_Cut"][2]
    assert b"[4 2] 0 d\n" in by_name["Dieline_Crease"][2]


def test_ai_export_embedded_cmyk_raster_and_clip_syntax(tmp_path: Path) -> None:
    """含半透明插图的位图应内嵌为精确字节长度的 8-bit CMYK XI 流，并以 F 结束（兼容 q/h/W/n/Q 裁剪组）。"""
    job = tmp_path / "raster_box"
    assert _cli("job", "init", str(job), "--style", "rte", "--L", "80", "--W", "50", "--H", "140")[0] == 0

    img = Image.new("RGBA", (600, 600), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((60, 60, 540, 540), fill=(210, 80, 50, 255))
    img_path = job / "flower.png"
    img.save(img_path)

    # 先在正面放一个矢量底框，使叠加其上的插图进入独立 Images 图层，同时底色保持纯矢量
    frame = job / "frame.svg"
    frame.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<rect x="2" y="2" width="96" height="96" fill="#F0E6D2"/>'
        "</svg>",
        encoding="utf-8",
    )
    assert _cli("art", "add", str(job), "--kind", "fill", "--color", "2,4,8,0")[0] == 0
    assert (
        _cli(
            "art", "add", str(job), "--kind", "vector", "--source", "frame.svg",
            "--panel", "front", "--box", "10,35,60,60",
        )[0]
        == 0
    )
    assert (
        _cli(
            "art", "add", str(job), "--kind", "image", "--source", "flower.png",
            "--panel", "front", "--box", "15,40,50,50",
        )[0]
        == 0
    )

    code, out = _cli("export", str(job), "--formats", "ai")
    assert code == 0, out
    ai_path = Path(out["data"]["pack_dir"]) / f"{Job.load(job).job_id}_production.ai"
    raw = ai_path.read_bytes()

    # 纯色底应向量化，只内嵌插图那一块 300 ppi CMYK 位图
    layers = _parse_ai_layers(raw)
    by_name = {name: body for name, _, _, body in layers}
    assert b"%AI5_BeginRaster" not in by_name["Background"]
    assert "Images" in by_name
    img_body = by_name["Images"]
    m = re.search(
        rb"%AI5_BeginRaster\n\(\) 1 XG\n"
        rb"\[[^\]]+\] (\d+) (\d+) 0 Xh\n"
        rb"\[[^\]]+\] 0 0 \1 \2 \1 \2 8 4 0 0 1 0\n"
        rb"%%BeginData: (\d+)\n"
        rb"XI\n",
        img_body,
    )
    assert m is not None, "Missing valid AI 8.0 CMYK XI raster block"
    w, h, declared = int(m.group(1)), int(m.group(2)), int(m.group(3))
    expected_payload = w * h * 4
    assert declared == len(b"XI\n") + expected_payload
    after_xi = img_body[m.end() :]
    assert after_xi[expected_payload : expected_payload + 27] == b"\n%%EndData\nXH\n%AI5_EndRaster\n"[:27]
    assert b"%AI5_EndRaster\nF\n" in img_body


def test_ai_export_linear_and_radial_gradients(tmp_path: Path) -> None:
    """SVG 里的线性与径向渐变应转为原生 AI 8.0 渐变定义（Bn / Bd / %_BS / BD）与 12 参 Bg 实例。"""
    job = tmp_path / "grad_box"
    assert _cli("job", "init", str(job), "--style", "rte", "--L", "80", "--W", "50", "--H", "140")[0] == 0

    svg = job / "grad.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        "<defs>"
        '<linearGradient id="g1" x1="0%" y1="0%" x2="100%" y2="0%">'
        '<stop offset="0%" stop-color="#009FE3"/>'
        '<stop offset="100%" stop-color="#E6007E"/>'
        "</linearGradient>"
        '<radialGradient id="g2" cx="50%" cy="50%" r="50%">'
        '<stop offset="0%" stop-color="#FFED00"/>'
        '<stop offset="100%" stop-color="#E30613"/>'
        "</radialGradient>"
        "</defs>"
        '<rect x="5" y="5" width="90" height="35" fill="url(#g1)"/>'
        '<circle cx="50" cy="70" r="22" fill="url(#g2)"/>'
        "</svg>",
        encoding="utf-8",
    )
    assert (
        _cli(
            "art", "add", str(job), "--kind", "vector", "--source", "grad.svg",
            "--panel", "front", "--box", "15,40,50,50",
        )[0]
        == 0
    )

    code, out = _cli("export", str(job), "--formats", "ai")
    assert code == 0, out
    ai_path = Path(out["data"]["pack_dir"]) / f"{Job.load(job).job_id}_production.ai"
    text = ai_path.read_bytes().decode("latin1")

    assert "\n2 Bn\n" in text
    assert "%AI5_BeginGradient: (PeGrad_1)\n(PeGrad_1) 0 2 Bd\n" in text
    assert "%AI5_BeginGradient: (PeGrad_2)\n(PeGrad_2) 1 2 Bd\n" in text
    assert " %_BS\n" in text and "\nBD\n%AI5_EndGradient\n" in text
    assert "\nBb\n" in text and "\n0 0 0 0 Bh\n" in text and "\n0 BB\n" in text
    # 校验 Bg 恰好 12 个参数（无多余参数）
    bg_matches = re.findall(r"1 \(PeGrad_\d+\) ([^\n]+) Bg\n", text)
    assert len(bg_matches) == 2
    for args_str in bg_matches:
        assert len(args_str.split()) == 10  # x y angle len a b c d tx ty (+ leading "1 (name)" = 12)


def test_ai_export_multipart_writes_each_part(tmp_path: Path) -> None:
    """多部件盒型（天地盖）应为每个部件写出独立分层 .ai 文件。"""
    job = tmp_path / "set_box"
    assert (
        _cli("job", "init", str(job), "--style", "tray_lid", "--L", "160", "--W", "120", "--H", "50")[0]
        == 0
    )
    code, out = _cli("export", str(job), "--formats", "ai")
    assert code == 0, out
    pack = Path(out["data"]["pack_dir"])
    job_id = Job.load(job).job_id
    assert {p.name for p in pack.iterdir()} == {
        f"{job_id}_base_production.ai",
        f"{job_id}_lid_production.ai",
    }
    for part in ("base", "lid"):
        layers = _parse_ai_layers((pack / f"{job_id}_{part}_production.ai").read_bytes())
        names = [n for n, _, _, _ in layers]
        assert {"Dieline_Cut", "Dieline_Crease", "Annotations"} <= set(names)


def test_ai_export_solid_background_stays_vector_under_isolated_images(tmp_path: Path) -> None:
    """纯色铺底上直接叠放面内孤立图片（无中间矢量阻挡层）时，Background 必须保持纯矢量色块，图片留在独立 Images 图层。"""
    job = tmp_path / "vec_bg_box"
    assert _cli("job", "init", str(job), "--style", "ste", "--L", "95", "--W", "55", "--H", "145")[0] == 0

    img = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((40, 40, 360, 360), fill=(180, 182, 185, 220))
    img.save(job / "shade.png")

    assert _cli("art", "add", str(job), "--kind", "fill", "--color", "2,2,4,0")[0] == 0
    assert (
        _cli(
            "art", "add", str(job), "--kind", "image", "--source", "shade.png",
            "--panel", "front", "--box", "20,30,50,50",
        )[0]
        == 0
    )

    code, out = _cli("export", str(job), "--formats", "ai")
    assert code == 0, out
    ai_path = Path(out["data"]["pack_dir"]) / f"{Job.load(job).job_id}_production.ai"
    layers = _parse_ai_layers(ai_path.read_bytes())
    by_name = {name: body for name, _, _, body in layers}
    assert "Background" in by_name
    assert b"%AI5_BeginRaster" not in by_name["Background"]
    assert b" k\n" in by_name["Background"] and b"\nf\nU\n" in by_name["Background"]
    assert "Images" in by_name
    assert by_name["Images"].count(b"%AI5_BeginRaster") == 1
