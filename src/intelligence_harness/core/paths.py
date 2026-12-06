"""Locations of bundled spec data.

Wheels ship the schemas inside the package (``intelligence_harness/_spec``).
A source checkout uses ``<repo>/spec``. ``IH_SPEC_DIR`` overrides both.
"""

from __future__ import annotations

import os
from pathlib import Path

_PACKAGE_ROOT = Path(__file__).resolve().parent.parent


def spec_dir() -> Path:
    env = os.environ.get("IH_SPEC_DIR")
    if env:
        return Path(env)
    bundled = _PACKAGE_ROOT / "_spec"
    if (bundled / "schemas").is_dir():
        return bundled
    for parent in _PACKAGE_ROOT.parents:
        candidate = parent / "spec"
        if (candidate / "schemas").is_dir():
            return candidate
    raise FileNotFoundError("spec directory not found; set IH_SPEC_DIR")


def schema_dir() -> Path:
    return spec_dir() / "schemas"
