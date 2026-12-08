# Example run bundle

`claim-support-brief-scripted/` is a run bundle (ADR-030) of the synthetic commuting scenario in
`tests/e2e/scenario.py`. The model is scripted, so the run made no network calls and cost nothing real; the spend
figures in `bundle.json` are the scripted model's pretend prices.

Check it, offline and without credentials:

```
uv run ih bundle verify examples/bundles/claim-support-brief-scripted --trust cR1koOtPs8/A/C3QsTl6OTdFRM3c/HcJt82tAwah4Nc=
```

The same public key is in `claim-support-brief-scripted.pub`. The private key was made for this one export and
thrown away, so the signature shows only that the files have not changed since the export. It says nothing about
who ran it. Read `NOTICE.md` in the bundle for what it does and does not prove.

Regenerate it with `.venv/bin/python tools/make_example_bundle.py` after a change to the bundle format. The key,
the run id and the timestamps change every time.
