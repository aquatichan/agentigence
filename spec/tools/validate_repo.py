#!/usr/bin/env python3
"""Repository self-check. Run from the repo root: python3 tools/validate_repo.py
Checks: schemas are valid 2020-12; examples, workflows, package manifests, contracts and role data validate;
workflow graphs are acyclic with resolvable inputs; every role has a contract file; every handoff has 11 sections;
every test id referenced in docs/handoffs exists in docs/15; relative markdown links resolve.
Exit code 0 only if everything passes.
"""
import json, re, sys, pathlib
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = pathlib.Path(__file__).resolve().parents[1]
errors, notes = [], []

schemas = {p.name: json.loads(p.read_text()) for p in (ROOT / "schemas").glob("*.schema.json")}
for name, s in schemas.items():
    try:
        Draft202012Validator.check_schema(s)
    except Exception as e:
        errors.append(f"schema {name}: {e}")
registry = Registry().with_resources([(name, Resource.from_contents(s)) for name, s in schemas.items()] +
                                     [(s["$id"], Resource.from_contents(s)) for s in schemas.values()])

def validate(instance, schema_name, label):
    v = Draft202012Validator(schemas[schema_name], registry=registry)
    errs = sorted(v.iter_errors(instance), key=lambda e: list(e.path))
    for e in errs[:5]:
        errors.append(f"{label}: {'/'.join(map(str, e.path))}: {e.message[:160]}")
    return not errs

n = 0
for p in (ROOT / "examples/instances").glob("*.example.json"):
    validate(json.loads(p.read_text()), p.name.replace(".example.json", ".schema.json"), str(p.relative_to(ROOT))); n += 1
for p in (ROOT / "workflows").glob("*.workflow.json"):
    wf = json.loads(p.read_text())
    validate(wf, "workflow.schema.json", str(p.relative_to(ROOT))); n += 1
    ids = [x["id"] for x in wf["nodes"]]
    if len(ids) != len(set(ids)):
        errors.append(f"{p.name}: duplicate node ids")
    declared = {x["name"] for x in wf["inputs"]}
    for x in wf["inputs"]:
        for rn in x["required_by_nodes"]:
            if rn not in ids:
                errors.append(f"{p.name}: input {x['name']} required_by unknown node {rn}")
        if x["required"] is False and x["on_missing"] == "refuse_run":
            errors.append(f"{p.name}: optional input {x['name']} cannot use on_missing=refuse_run")
    seen = set()
    for node in wf["nodes"]:  # nodes must be listed in topological order
        for i in node["inputs"]:
            if i.startswith("input:") and i[6:] not in declared:
                errors.append(f"{p.name}: node {node['id']} reads undeclared input {i}")
            if not i.startswith("input:") and i not in seen:
                errors.append(f"{p.name}: node {node['id']} input {i} not defined earlier (cycle or dangling)")
        seen.add(node["id"])
    for g in wf["gates"]:
        for a in g["after"]:
            if a not in seen:
                errors.append(f"{p.name}: gate {g['id']} after unknown node {a}")
    for o in wf["outputs"]:
        if o not in seen:
            errors.append(f"{p.name}: output {o} unknown")
pkg = ROOT / "examples/packages/passage-locator"
for p in pkg.glob("*agentigence.json"):
    validate(json.loads(p.read_text()), "package-manifest.schema.json", str(p.relative_to(ROOT))); n += 1
for p in pkg.glob("contract.*.json"):
    validate(json.loads(p.read_text()), "capability-contract.schema.json", str(p.relative_to(ROOT))); n += 1
roles = json.loads((ROOT / "data/roles.json").read_text())
for r in roles:
    validate(r, "role-contract.schema.json", f"role {r['v4_number']}"); n += 1
    f = ROOT / "docs/roles" / f"{r['v4_number']:02d}-{r['role_id']}.md"
    if not f.exists():
        errors.append(f"missing contract file for role {r['v4_number']}")
    if r["disposition"] == "merged" and r["merged_into"] not in {x["role_id"] for x in roles}:
        errors.append(f"role {r['v4_number']} merged into unknown {r['merged_into']}")
if len(roles) != 55:
    errors.append(f"expected 55 roles, found {len(roles)}")

# handoffs: 11 sections
for h in sorted((ROOT / "handoffs").glob("H*.md")):
    secs = re.findall(r"^## (\d+)\.", h.read_text(), re.M)
    if [int(s) for s in secs] != list(range(1, 12)):
        errors.append(f"{h.name}: sections {secs} != 1..11")

# test id coverage
tests_doc = (ROOT / "docs/15-acceptance-tests.md").read_text()
defined = set(re.findall(r"\| (T-[A-Z]+-\d+) \|", tests_doc))
pat = re.compile(r"\bT-([A-Z]+)-(\d+)(?:\s*(?:…|\.\.\.|,)\s*(\d+))?")
referenced = set()
for f in list((ROOT / "docs").rglob("*.md")) + list((ROOT / "handoffs").glob("*.md")):
    if "record" in f.parts:
        continue
    for m in pat.finditer(f.read_text()):
        a = int(m.group(2)); b = int(m.group(3)) if m.group(3) else a
        for k in range(a, max(a, b) + 1):
            referenced.add(f"T-{m.group(1)}-{k}")
missing = sorted(referenced - defined)
if missing:
    errors.append(f"test ids referenced but not defined in docs/15: {missing}")
notes.append(f"{len(defined)} test ids defined; {len(referenced)} referenced")

# links
link = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
nlinks = 0
for f in list(ROOT.rglob("*.md")):
    for m in link.finditer(f.read_text()):
        t = m.group(1)
        if t.startswith(("http://", "https://", "mailto:")):
            continue
        nlinks += 1
        if not (f.parent / t).resolve().exists():
            errors.append(f"broken link in {f.relative_to(ROOT)}: {t}")
notes.append(f"{n} instances validated; {nlinks} relative links checked")

print("\n".join(notes))
if errors:
    print(f"FAIL: {len(errors)} problem(s)")
    print("\n".join(errors))
    sys.exit(1)
print("PASS")
