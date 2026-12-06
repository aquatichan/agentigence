# H01 completion report

- Commit: 07bb811 (with fixes in b5389c8)
- Tests run (local, Python 3.13 and 3.12, inside a network namespace via `unshare -rn`; the reviewer reproduced both):
  - Schema round-trip (8 examples, 5 workflows, 2 package manifests, 1 capability contract, 55 role records): pass
  - T-OFF-1, skeleton form (guard blocks every known network route, including raw `_socket`, UDP, DNS, asyncio and loopback; CLI works with `IH_OFFLINE=1`; package import touches no sockets): pass
  - ruff, ruff format, mypy --strict on src/, generated-model drift check, spec self-check: pass
- Tests not run and why:
  - Full T-OFF-1 needs a mock workflow (H08).
  - **CI has never run**: there is no GitHub repository yet. `.github/workflows/ci.yml` is written and was reviewed by reading only. The Linux step needs `ip` (iproute2), which is present on GitHub runners but could not be checked here.
- Deviations:
  - Models are generated with datamodel-code-generator (`tools/gen_models.py`). Short names live in `core/types.py`. CI fails if the generated models drift from the schemas.
  - Schemas ship inside the wheel (`intelligence_harness/_spec/schemas`).
  - The network guard is an audit hook, not a socket monkeypatch, because the independent review showed the monkeypatch could be bypassed.
  - A local HTTPS proxy on 127.0.0.1 was reachable, so loopback is blocked too.
  - Licence: Apache-2.0 at H01 (the spec candidate, docs/12 §8). Briefly MIT after merging into the owner's repo (created with MIT); the owner then chose Apache-2.0.
- Measurements: about 2,050 lines of hand-written Python in src, tests and tools at the time of the H02 fixes; models generated. Spend $0.
- Open issues: Windows is unsupported (`fcntl` in the writer lock), not yet documented outside CONTRIBUTING.
