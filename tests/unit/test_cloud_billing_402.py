"""HTTP 402 Payment Required handling in cloud client (dormant until server enables billing)."""

from __future__ import annotations

import json

import pytest

from pacxio import messages
from pacxio.cloud.client import _http_error_status


def test_http_402_export_and_zoom_errors_localized(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = json.dumps(
        {
            "detail": "Exporting requires 1 credit",
            "code": "PAYMENT_REQUIRED",
            "reason": "no_credits",
            "available_credits": 0,
            "pricing_url": "https://pacxio.dev/pricing",
            "account_url": "https://api.pacxio.dev/account",
        }
    ).encode()
    zoom_payload = json.dumps(
        {
            "detail": "Zoom requires credits",
            "code": "PAYMENT_REQUIRED",
            "reason": "zoom_requires_credits",
            "available_credits": 0,
            "pricing_url": "https://pacxio.dev/pricing",
            "account_url": "https://api.pacxio.dev/account",
        }
    ).encode()

    monkeypatch.setenv(messages.LANG_ENV, "en")
    e_en = _http_error_status(402, payload, "https://api.pacxio.dev/v1/jobs/j1/runs")
    assert e_en.id == "PAYMENT_REQUIRED" and e_en.status_code == 402
    assert "pacxio.dev/pricing" in e_en.fix and "pacxio export" in e_en.fix

    z_en = _http_error_status(402, zoom_payload, "https://api.pacxio.dev/v1/jobs/j1/crop")
    assert z_en.id == "PAYMENT_REQUIRED" and "api.pacxio.dev/account" in z_en.fix

    monkeypatch.setenv(messages.LANG_ENV, "zh")
    e_zh = _http_error_status(402, payload, "https://api.pacxio.dev/v1/jobs/j1/runs")
    assert e_zh.id == "PAYMENT_REQUIRED" and "导出额度" in e_zh.message and "无需重做" in e_zh.fix

    z_zh = _http_error_status(402, zoom_payload, "https://api.pacxio.dev/v1/jobs/j1/crop")
    assert z_zh.id == "PAYMENT_REQUIRED" and "局部细节" in z_zh.message
