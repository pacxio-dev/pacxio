from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pacxio.export.cf2 import dieline_to_cf2, write_cf2
    from pacxio.export.dxf import dieline_to_dxf
    from pacxio.export.pdf import write_dieline_pdf, write_proof_pdf
    from pacxio.export.svg import dieline_to_svg

_LAZY: dict[str, tuple[str, str]] = {
    "dieline_to_cf2": ("pacxio.export.cf2", "dieline_to_cf2"),
    "write_cf2": ("pacxio.export.cf2", "write_cf2"),
    "dieline_to_dxf": ("pacxio.export.dxf", "dieline_to_dxf"),
    "write_dieline_pdf": ("pacxio.export.pdf", "write_dieline_pdf"),
    "write_proof_pdf": ("pacxio.export.pdf", "write_proof_pdf"),
    "dieline_to_svg": ("pacxio.export.svg", "dieline_to_svg"),
}


def __getattr__(name: str) -> Any:
    target = _LAZY.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod_name, attr = target
    val = getattr(import_module(mod_name), attr)
    globals()[name] = val
    return val


__all__ = [
    "dieline_to_cf2",
    "dieline_to_dxf",
    "dieline_to_svg",
    "write_cf2",
    "write_dieline_pdf",
    "write_proof_pdf",
]
