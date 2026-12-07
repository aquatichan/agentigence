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
    # Source checkout: src/intelligence_harness -> repo root, identified by its pyproject.
    repo = _PACKAGE_ROOT.parent.parent
    pyproject = repo / "pyproject.toml"
    if (
        (repo / "spec" / "schemas").is_dir()
        and pyproject.is_file()
        and 'name = "agentigence"' in pyproject.read_text(encoding="utf-8")
    ):
        return repo / "spec"
    raise FileNotFoundError("spec directory not found; set IH_SPEC_DIR")


def schema_dir() -> Path:
    return spec_dir() / "schemas"


def catalogue_dir() -> Path:
    """First-party packages and the lockfile: ``_catalogue`` in a wheel, ``<repo>/packages`` in a checkout."""
    env = os.environ.get("IH_CATALOGUE_DIR")
    if env:
        return Path(env)
    bundled = _PACKAGE_ROOT / "_catalogue"
    if (bundled / "agentigence").is_dir():
        return bundled
    repo = spec_dir().parent
    if (repo / "packages" / "agentigence").is_dir():
        return repo / "packages"
    raise FileNotFoundError("package catalogue not found; set IH_CATALOGUE_DIR")


def lockfile_path() -> Path:
    """``ih.lock.json``: next to the catalogue in a wheel, at the repository root in a checkout."""
    cat = catalogue_dir()
    inside = cat / "ih.lock.json"
    return inside if inside.is_file() or cat.name == "_catalogue" else cat.parent / "ih.lock.json"
