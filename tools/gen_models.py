"""Regenerate pydantic models from spec/schemas.

Usage: uv run python tools/gen_models.py [--check]

The generated package lives at src/intelligence_harness/core/models/. Do not edit
it by hand; edit the schema (spec/schemas) and rerun. `--check` exits non-zero if
the committed models differ from a fresh generation (used in CI).
"""

from __future__ import annotations

import filecmp
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "spec" / "schemas"
TARGET = ROOT / "src" / "intelligence_harness" / "core" / "models"

ARGS = [
    "--input-file-type",
    "jsonschema",
    "--output-model-type",
    "pydantic_v2.BaseModel",
    "--target-python-version",
    "3.12",
    "--use-annotated",
    "--field-constraints",
    "--use-standard-collections",
    "--use-union-operator",
    "--enum-field-as-literal",
    "all",
    "--use-schema-description",
    "--disable-timestamp",
    "--formatters",
    "ruff-format",
]


def generate(out: Path) -> None:
    cmd = [sys.executable, "-m", "datamodel_code_generator", "--input", str(SCHEMAS), "--output", str(out), *ARGS]
    subprocess.run(cmd, check=True)


def same_tree(a: Path, b: Path) -> bool:
    cmp = filecmp.dircmp(a, b, ignore=["__pycache__", ".ruff_cache"])
    if cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files:
        return False
    return all(same_tree(a / d, b / d) for d in cmp.common_dirs)


def main() -> int:
    check = "--check" in sys.argv
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "models"
        generate(out)
        if check:
            if not same_tree(out, TARGET):
                print("models are out of date: run `uv run python tools/gen_models.py`", file=sys.stderr)
                return 1
            print("models up to date")
            return 0
        if TARGET.exists():
            shutil.rmtree(TARGET)
        shutil.copytree(out, TARGET, ignore=shutil.ignore_patterns(".ruff_cache", "__pycache__"))
    print(f"wrote {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
