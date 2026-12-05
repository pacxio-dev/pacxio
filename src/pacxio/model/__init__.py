from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pacxio.model.common import Issue, Result
    from pacxio.model.dieline import Dieline, Edge, EdgeType, Hinge, Panel, PanelRole
    from pacxio.model.job import Job
    from pacxio.model.profile import Material, Profile

_LAZY: dict[str, tuple[str, str]] = {
    "Issue": ("pacxio.model.common", "Issue"),
    "Result": ("pacxio.model.common", "Result"),
    "Dieline": ("pacxio.model.dieline", "Dieline"),
    "Edge": ("pacxio.model.dieline", "Edge"),
    "EdgeType": ("pacxio.model.dieline", "EdgeType"),
    "Hinge": ("pacxio.model.dieline", "Hinge"),
    "Panel": ("pacxio.model.dieline", "Panel"),
    "PanelRole": ("pacxio.model.dieline", "PanelRole"),
    "Job": ("pacxio.model.job", "Job"),
    "Material": ("pacxio.model.profile", "Material"),
    "Profile": ("pacxio.model.profile", "Profile"),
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
    "Dieline",
    "Edge",
    "EdgeType",
    "Hinge",
    "Issue",
    "Job",
    "Material",
    "Panel",
    "PanelRole",
    "Profile",
    "Result",
]
