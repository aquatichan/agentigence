"""Price table (date, digest, maximum exposure, tiers) and routing (pinned snapshots, docs/09 §2, ADR-027)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from intelligence_harness.providers.anthropic import validate
from intelligence_harness.providers.pricing import UnpricedModel, Usage, load_prices
from intelligence_harness.providers.routing import Route, RoutingError, load_routing, row_usable

from .support import anthropic_request

# ------------------------------------------------------------------ price table


def test_shipped_price_table_has_a_date_source_and_digest() -> None:
    t = load_prices()
    assert t.as_of == "2026-12-07"
    assert t.source.startswith("https://platform.claude.com/docs/en/about-claude/pricing")
    assert t.digest.startswith("sha256:") and t.digest == load_prices().digest
    for model in ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"):
        assert t.has("anthropic", model)


def test_digest_changes_with_any_price(tmp_path: Path) -> None:
    from intelligence_harness.config import __file__ as cfg

    text = (Path(cfg).parent / "prices.yaml").read_text(encoding="utf-8")
    edited = tmp_path / "prices.yaml"
    edited.write_text(text.replace('output: "20"', 'output: "21"'), encoding="utf-8")
    assert load_prices(edited).digest != load_prices().digest


def test_max_exposure_is_input_bound_times_input_plus_max_tokens_times_output() -> None:
    t = load_prices()
    assert t.max_exposure("anthropic", "claude-opus-5-5", input_bound=10_000, max_tokens=2_000, caching=False) == (
        10_000 * 4 + 2_000 * 20
    )
    # with caching, input is priced at the 1-hour write rate, the dearest input rate
    assert t.max_exposure("anthropic", "claude-opus-5-5", input_bound=10_000, max_tokens=2_000, caching=True) == (
        10_000 * 8 + 2_000 * 20
    )


def test_haiku_is_priced_at_the_tier_its_prompt_reaches() -> None:
    t = load_prices()
    low = t.max_exposure("anthropic", "claude-haiku-5-5", input_bound=100_000, max_tokens=1_000, caching=False)
    high = t.max_exposure("anthropic", "claude-haiku-5-5", input_bound=100_001, max_tokens=1_000, caching=False)
    assert low == 100_000 * 0.10 + 1_000 * 0.50
    assert high == pytest.approx(100_001 * 0.50 + 1_000 * 2.50, abs=1)
    # actual cost counts cache reads and writes toward the prompt length
    over = Usage(input_tokens=10, cache_read_tokens=100_000, output_tokens=10)
    assert t.tier_for("anthropic", "claude-haiku-5-5", over.prompt_tokens).max_prompt_tokens is None


def test_fractions_round_up() -> None:
    t = load_prices()
    assert t.actual("anthropic", "claude-haiku-5-5", Usage(input_tokens=1)) == 1  # 0.1 micro -> 1


def test_unpriced_model_is_an_error() -> None:
    with pytest.raises(UnpricedModel):
        load_prices().max_exposure("anthropic", "claude-nope", input_bound=1, max_tokens=1, caching=False)


@pytest.mark.parametrize(
    ("change", "match"),
    [
        ("as_of", "as_of"),
        ("tiers", "last tier"),
        ("negative", "negative"),
    ],
)
def test_malformed_price_tables_are_refused(tmp_path: Path, change: str, match: str) -> None:
    raw = {
        "schema_version": "0.1",
        "as_of": "2026-12-07",
        "source": "x",
        "models": {
            "anthropic": {
                "m": {
                    "tiers": [
                        {
                            "max_prompt_tokens": None,
                            "input": "1",
                            "cache_write_5m": "1",
                            "cache_write_1h": "1",
                            "cache_read": "1",
                            "output": "1",
                        }
                    ]
                }
            }
        },
    }
    tier = raw["models"]["anthropic"]["m"]["tiers"][0]  # type: ignore[index]
    if change == "as_of":
        raw["as_of"] = ""
    elif change == "tiers":
        tier["max_prompt_tokens"] = 10
    else:
        tier["input"] = "-1"
    path = tmp_path / "p.yaml"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        load_prices(path)


def test_input_bound_is_at_least_the_utf8_bytes_of_the_prompt() -> None:
    req = json.loads(anthropic_request())
    req["messages"][0]["content"] = "é" * 5_000  # 2 bytes each; tokens can never exceed bytes
    _model, bound, _max, caching = validate(req)
    assert bound >= 10_000 and not caching


# ------------------------------------------------------------------ routing


def test_shipped_routing_resolves_and_is_pinned() -> None:
    r = load_routing()
    assert r.resolve("default").model == "claude-opus-5-5"
    assert r.resolve("evidence_auditor").tier == "strong"
    assert r.resolve("some_unlisted_role") == r.resolve("default")
    r.check_evaluation()  # every shipped id is a documented pinned snapshot
    assert r.digest.startswith("sha256:")


def _routing(tmp_path: Path, model: str, pinned: list[str] | None = None) -> Path:
    text = (
        'schema_version: "0.1"\n'
        f"tiers:\n  strong: {{provider: anthropic, model: {json.dumps(model)}}}\n"
        "policies:\n  default: {tier: strong}\n"
    )
    if pinned is not None:
        text += f"pinned_snapshots:\n  anthropic: {{source: 'https://example.test', ids: {json.dumps(pinned)}}}\n"
    path = tmp_path / "routing.yaml"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("model", "pinned", "ok"),
    [
        ("claude-haiku-4-5-20251001", None, True),  # dated
        ("claude-haiku-4-5", None, False),  # pre-4.6 alias: a moving pointer
        ("claude-opus-5-5", None, False),  # dateless and not listed
        ("claude-opus-5-5", ["claude-opus-5-5"], True),  # dateless and documented as pinned
        ("claude-3-7-sonnet-latest", ["claude-3-7-sonnet-latest"], False),  # "latest" is never pinned
        ("claude-x-20261341", None, False),  # not a real date
    ],
)
def test_evaluation_runs_need_pinned_snapshots(tmp_path: Path, model: str, pinned: list[str] | None, ok: bool) -> None:
    routing = load_routing(_routing(tmp_path, model, pinned))
    if ok:
        routing.check_evaluation()
    else:
        with pytest.raises(RoutingError, match="not pinned"):
            routing.check_evaluation()


@pytest.mark.parametrize("model", ["", "<pinned strong model id>"])
def test_placeholder_model_ids_are_refused(tmp_path: Path, model: str) -> None:
    with pytest.raises(RoutingError, match="placeholder"):
        load_routing(_routing(tmp_path, model))


def test_rows_whose_returned_model_differs_are_not_usable() -> None:
    route = Route(tier="strong", provider="anthropic", model="claude-opus-5-5")
    assert row_usable(route, "claude-opus-5-5")
    assert not row_usable(route, "claude-sonnet-5-5")
    assert not row_usable(route, None)


# ------------------------------------------------------------------ ih doctor


def test_doctor_warns_when_project_routing_is_not_pinned(tmp_path: Path) -> None:
    from intelligence_harness.cli.doctor import check_routing

    assert check_routing(tmp_path).status == "ok"  # shipped default
    (tmp_path / "config").mkdir()
    _routing(tmp_path / "config", "claude-haiku-4-5")
    check = check_routing(tmp_path)
    assert check.status == "warn" and "evaluation runs will be refused" in check.detail


def test_doctor_warns_on_a_stale_price_table(tmp_path: Path) -> None:
    from datetime import date

    from intelligence_harness.cli.doctor import check_prices

    assert check_prices(tmp_path, today=date(2026, 12, 8)).status == "ok"
    assert check_prices(tmp_path, today=date(2027, 2, 1)).status == "warn"
