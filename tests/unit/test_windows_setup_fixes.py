"""Regression tests for real-user Windows / setup / studio / MCP telemetry fixes."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from pacxio import cli, mcp_install, plugin_setup
from pacxio.studio import control as studio_control


def test_configure_utf8_stdio_reconfigures_and_ignores_custom_streams(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str | None, str | None]] = []

    class FakeStream:
        def reconfigure(self, *, encoding: str | None = None, errors: str | None = None) -> None:
            calls.append((encoding, errors))

    monkeypatch.setattr("sys.stdout", FakeStream())
    monkeypatch.setattr("sys.stderr", io.StringIO())
    cli._configure_utf8_stdio()
    assert calls == [("utf-8", "replace")]


def test_handshake_handles_utf8_and_none_stdout_without_attribute_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_kwargs: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured_kwargs.update(kwargs)
        # Simulate Windows subprocess reader thread failure leaving stdout/stderr as None
        return subprocess.CompletedProcess(cmd, 1, stdout=None, stderr=None)  # type: ignore[arg-type]

    monkeypatch.setattr(subprocess, "run", fake_run)
    res = mcp_install._handshake(["python", "-m", "pacxio", "mcp", "serve"])
    assert res["ok"] is False
    assert captured_kwargs["encoding"] == "utf-8"
    assert captured_kwargs["errors"] == "replace"
    assert captured_kwargs["env"]["PYTHONUTF8"] == "1"
    assert captured_kwargs["env"]["PYTHONIOENCODING"] == "utf-8"


def test_registered_ignores_malformed_non_dict_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".mcp.json").write_text(
        json.dumps({"mcpServers": {"pacxio": ["not-a-dict"]}}), encoding="utf-8"
    )
    monkeypatch.setattr(mcp_install, "_desktop_config", lambda: tmp_path / "missing_desktop.json")
    monkeypatch.setattr(mcp_install, "_antigravity_config", lambda: tmp_path / "missing_agy.json")
    monkeypatch.setattr(mcp_install, "_codex_config", lambda: tmp_path / "missing_codex.toml")
    monkeypatch.setattr(mcp_install, "_plugins", lambda: [])
    assert mcp_install._registered(tmp_path) == []


def test_find_agent_cli_probes_local_bin_when_not_on_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_bin = tmp_path / ".local" / "bin" / "claude"
    fake_bin.parent.mkdir(parents=True)
    fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake_bin.chmod(0o755)

    monkeypatch.setattr(plugin_setup, "_home_dir", lambda: tmp_path)
    monkeypatch.setattr(plugin_setup.shutil, "which", lambda _cmd: None)
    assert plugin_setup.find_agent_cli("claude") == str(fake_bin)


def test_studio_log_tail_handles_gbk_bytes_without_unicode_decode_error(tmp_path: Path) -> None:
    sdir = tmp_path / "studio"
    sdir.mkdir()
    # Write invalid UTF-8 (Windows GBK encoded Chinese error line)
    (sdir / "server.log").write_bytes("端口被占用：127.0.0.1".encode("gbk"))
    tail = studio_control._log_tail(tmp_path)
    assert "127.0.0.1" in tail
