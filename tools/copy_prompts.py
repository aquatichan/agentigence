"""Copy role prompts from the spec into the brief's packages, byte for byte (H08 §5, ADR-029 §2).

Each prompt package's ``prompt.md`` is: the role's system prompt (docs/roles/NN-*.md, "## System prompt"), then
the workflow block from docs/06 or docs/08 where one exists, then the package's own ``output.md`` (the host's
output format, authored in ADR-029, not copied). ``prompt.json`` records where each block came from and its digest.

    python tools/copy_prompts.py          # write prompt.md and prompt.json
    python tools/copy_prompts.py --check  # exit 1 if any package differs from the spec
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "spec" / "docs"
PACKAGES = ROOT / "packages" / "agentigence"

# package dir -> (role doc, (doc, section heading) of the workflow block or None)
SOURCES: dict[str, tuple[str, tuple[str, str] | None]] = {
    "intake-analyst": ("roles/02-intake_analyst.md", ("06-orchestration-prompts.md", "## 3. Intake prompt")),
    "passage-locator": ("roles/14-investigator.md", None),
    "support-reader": ("roles/48-evidence_auditor.md", ("08-verification-prompts.md", "## 2. Semantic support prompt")),
    "counterexample-reviewer": (
        "roles/39-counterexample_reviewer.md",
        ("08-verification-prompts.md", "## 3. Counterexample prompt"),
    ),
    "adjudicator": ("roles/51-adjudicator.md", ("08-verification-prompts.md", "## 4. Adjudication prompt")),
    "report-writer": ("roles/54-report_writer.md", None),
}
FENCE = re.compile(r"```text\n(.*?)\n```", re.DOTALL)


def block_after(path: Path, heading: str) -> str:
    text = path.read_text(encoding="utf-8")
    at = text.find(heading)
    if at < 0:
        raise SystemExit(f"{path}: heading {heading!r} not found")
    match = FENCE.search(text, at)
    if match is None:
        raise SystemExit(f"{path}: no text block after {heading!r}")
    return match.group(1)


def digest(s: str) -> str:
    return "sha256:" + hashlib.sha256(s.encode("utf-8")).hexdigest()


def build(name: str) -> tuple[str, str]:
    role_doc, workflow = SOURCES[name]
    blocks = [("role system prompt", f"spec/docs/{role_doc}", block_after(SPEC / role_doc, "## System prompt"))]
    if workflow is not None:
        doc, heading = workflow
        blocks.append(("workflow block", f"spec/docs/{doc} {heading}", block_after(SPEC / doc, heading)))
    output = (PACKAGES / name / "output.md").read_text(encoding="utf-8").strip()
    blocks.append(("host output format (ADR-029, not copied)", f"packages/agentigence/{name}/output.md", output))
    prompt = "\n\n".join(b[2] for b in blocks) + "\n"
    record = {
        "prompt_digest": digest(prompt),
        "blocks": [{"what": w, "from": src, "digest": digest(text)} for w, src, text in blocks],
    }
    return prompt, json.dumps(record, indent=1) + "\n"


def main(argv: list[str]) -> int:
    check = "--check" in argv
    bad = []
    for name in SOURCES:
        prompt, record = build(name)
        for fname, content in (("prompt.md", prompt), ("prompt.json", record)):
            path = PACKAGES / name / fname
            if check:
                if not path.is_file() or path.read_text(encoding="utf-8") != content:
                    bad.append(str(path.relative_to(ROOT)))
            else:
                path.write_text(content, encoding="utf-8")
    if bad:
        print("prompts differ from the spec copy:", *bad, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
