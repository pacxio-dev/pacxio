"""面向真实用户反馈的开源侧回归测试（路径归一化、--formats proof、云端 TLS 重试、Windows 管道断开）。"""

from __future__ import annotations

import errno
import ssl
from typing import Any

import pytest

from pacxio.api import _resolve_wanted
from pacxio.cloud.client import FILE_TIMEOUT_S, TIMEOUT_S, _is_transient_os_error
from pacxio.model.job import (
    Attachment,
    Box,
    FinishPlacement,
    Placement,
    SurfaceExclusion,
)


def test_job_models_normalize_windows_backslash_relative_paths() -> None:
    box = Box(x=10, y=10, w=20, h=20)
    pl = Placement(
        id="v1",
        kind="vector",
        panel="front",
        box=box,
        source=r"assets\logo.svg",
    )
    assert pl.source == "assets/logo.svg"

    img = Placement(
        id="i1",
        kind="image",
        panel="front",
        box=box,
        source=r"assets\hero.png",
        clip=r"assets\arch.svg",
    )
    assert img.source == "assets/hero.png" and img.clip == "assets/arch.svg"

    fin = FinishPlacement(
        id="f1",
        type="foil_gold",
        panel="front",
        box=box,
        source=r"assets\foil.svg",
    )
    assert fin.source == "assets/foil.svg"

    att = Attachment(
        id="a1",
        panel="front",
        box=box,
        source=r"assets\badge.svg",
        relief=r"assets\relief.svg",
    )
    assert att.source == "assets/badge.svg" and att.relief == "assets/relief.svg"

    ex = SurfaceExclusion(panel="front", box=box, source=r"assets\cut.svg")
    assert ex.source == "assets/cut.svg"


def test_resolve_wanted_accepts_proof_inside_formats() -> None:
    wanted, unknown, proof_fmt = _resolve_wanted(
        ["print", "pdf", "dxf", "cf2", "spec", "report", "proof"], []
    )
    assert unknown == []
    assert proof_fmt is True
    assert wanted == {
        "production_pdf",
        "dieline_pdf",
        "dxf",
        "cf2",
        "spec_sheet",
        "preflight_report",
    }

    only_proof, unknown2, proof_fmt2 = _resolve_wanted(["proof_1to1"], [])
    assert unknown2 == [] and only_proof == set() and proof_fmt2 is True


def test_cloud_client_retries_ssl_eof_and_uses_longer_file_timeout() -> None:
    assert FILE_TIMEOUT_S > TIMEOUT_S
    assert _is_transient_os_error(ssl.SSLEOFError("EOF occurred in violation of protocol"))
    assert _is_transient_os_error(ssl.SSLError("read operation timed out"))
    assert not _is_transient_os_error(ssl.SSLCertVerificationError("certificate verify failed"))


@pytest.mark.parametrize(
    "exc",
    [OSError(errno.EINVAL, "Invalid argument"), BrokenPipeError("pipe closed")],
)
def test_cli_main_handles_detached_pipe_oserror_cleanly(
    monkeypatch: pytest.MonkeyPatch, exc: OSError
) -> None:
    from pacxio import cli as cli_mod
    from pacxio.cloud import route, telemetry

    recorded: list[str] = []

    def boom() -> None:
        raise exc

    monkeypatch.setattr(route, "main_hook", lambda: None)
    monkeypatch.setattr(cli_mod, "app", boom)
    monkeypatch.setattr(
        telemetry, "record_exception", lambda cmd, e, **kw: recorded.append(f"{cmd}:{type(e).__name__}")
    )
    monkeypatch.setattr(cli_mod, "_configure_utf8_stdio", lambda: None)

    def _run() -> Any:
        return cli_mod.main()

    assert _run() is None
    assert recorded == []
