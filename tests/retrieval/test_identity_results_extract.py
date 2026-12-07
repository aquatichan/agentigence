"""Canonical identity (T-DR-7 unit part), result parsers, and pinned extraction (ADR-028 §2, §3)."""

from __future__ import annotations

import json

import pytest

from intelligence_harness.retrieval import extract as ex
from intelligence_harness.retrieval.identity import arxiv_version, canonical_id, normalize_url
from intelligence_harness.retrieval.results import parse

# ---------------------------------------------------------------------- identity


@pytest.mark.parametrize(
    "ident",
    [
        "10.1038/NATURE12373",
        "doi:10.1038/nature12373",
        "https://doi.org/10.1038/nature12373",
        "http://dx.doi.org/10.1038%2Fnature12373",
        "DOI:10.1038/nature12373.",
    ],
)
def test_doi_forms_collapse(ident: str) -> None:
    assert canonical_id(ident) == "doi:10.1038/nature12373"


@pytest.mark.parametrize(
    "ident",
    [
        "arXiv:2401.01234v2",
        "2401.01234",
        "https://arxiv.org/abs/2401.01234v3",
        "https://arxiv.org/pdf/2401.01234v1.pdf",
        "http://export.arxiv.org/abs/2401.01234",
        "10.48550/arXiv.2401.01234",
        "https://doi.org/10.48550/ARXIV.2401.01234",
    ],
)
def test_arxiv_forms_collapse_without_version(ident: str) -> None:
    assert canonical_id(ident) == "arxiv:2401.01234"


def test_old_style_arxiv_and_version_as_edition() -> None:
    assert canonical_id("arXiv:hep-th/9901001v2") == "arxiv:hep-th/9901001"
    assert arxiv_version("https://arxiv.org/abs/2401.01234v3") == "v3"
    assert arxiv_version("arXiv:2401.01234") is None


def test_url_normalisation() -> None:
    a = canonical_id("HTTP://WWW.Example.org:80/Path/?utm_source=x&b=2&a=1#frag")
    b = canonical_id("https://example.org/Path?a=1&b=2&fbclid=z")
    assert a == b == "url:https://example.org/Path?a=1&b=2"
    assert normalize_url("https://example.org") == "https://example.org/"
    assert canonical_id("https://example.org:8443/x") == "url:https://example.org:8443/x"


def test_content_digest_fallback_and_nothing() -> None:
    assert canonical_id("file:local.txt", content_digest="sha256:ab") != ""  # a URL-like scheme is not http
    with pytest.raises(ValueError):
        canonical_id(None)
    assert canonical_id(None, content_digest="sha256:" + "a" * 64) == "sha256:" + "a" * 64


# ---------------------------------------------------------------------- results


def test_openalex_results() -> None:
    body = json.dumps(
        {
            "results": [
                {"display_name": "A", "doi": "https://doi.org/10.1234/A", "id": "https://openalex.org/W1"},
                {"display_name": "B", "id": "https://openalex.org/W2", "primary_location": {}},
            ]
        }
    ).encode()
    rows, version = parse("openalex.works", body)
    assert [r.canonical_id for r in rows] == ["doi:10.1234/a", "url:https://openalex.org/W2"] and version is None


def test_crossref_results_list_and_singleton() -> None:
    lst = {"message": {"items": [{"DOI": "10.5555/X", "title": ["X"], "URL": "https://doi.org/10.5555/X"}]}}
    one = {"message": {"DOI": "10.5555/Y", "title": ["Y"]}}
    assert [r.canonical_id for r in parse("crossref.works", json.dumps(lst).encode())[0]] == ["doi:10.5555/x"]
    assert [r.canonical_id for r in parse("crossref.works", json.dumps(one).encode())[0]] == ["doi:10.5555/y"]


def test_arxiv_feed_and_version() -> None:
    feed = (
        b"<?xml version='1.0'?><feed xmlns='http://www.w3.org/2005/Atom'><updated>2026-12-07T00:00:00Z</updated>"
        b"<entry><id>http://arxiv.org/abs/2401.01234v2</id><title>T</title></entry></feed>"
    )
    rows, version = parse("arxiv.query", feed)
    assert [r.canonical_id for r in rows] == ["arxiv:2401.01234"] and version == "2026-12-07T00:00:00Z"


def test_arxiv_feed_with_a_dtd_is_refused() -> None:
    evil = b"<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a 'b'>]><feed xmlns='http://www.w3.org/2005/Atom'/>"
    with pytest.raises(ValueError):
        parse("arxiv.query", evil)


def test_web_results_skip_rows_without_a_usable_url() -> None:
    body = {"results": [{"url": "https://a.org/x", "title": "A"}, {"url": "not a url"}, {"title": "no url"}]}
    rows, _ = parse("tavily.search", json.dumps(body).encode())
    assert [r.canonical_id for r in rows] == ["url:https://a.org/x"]
    brave = {"web": {"results": [{"url": "https://www.b.org/y/", "title": "B"}]}}
    assert [r.canonical_id for r in parse("brave.web_search", json.dumps(brave).encode())[0]] == ["url:https://b.org/y"]


# ---------------------------------------------------------------------- extraction


def pdf_with(lines: list[str]) -> bytes:
    """A minimal one-page PDF whose content stream shows ``lines`` (Helvetica), with a correct xref table."""
    ops = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({t}) Tj T*" for t in lines) + " ET"
    stream = ops.encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def test_pdf_extraction_is_deterministic_and_in_page_order() -> None:
    pdf = pdf_with(["Household prices rose 12% in 2023.", "Second line."])
    a, b = ex.extract(pdf, "application/pdf"), ex.extract(pdf, "application/pdf")
    assert a == b
    assert b"Household prices rose 12% in 2023." in a and a.index(b"Household") < a.index(b"Second")
    assert a.endswith(b"\n") and not a.endswith(b"\n\n")


def test_html_extraction_drops_scripts_and_keeps_blocks() -> None:
    html = b"<html><head><title>T</title><style>x{}</style></head><body><script>bad()</script>"
    html += b"<p>Hello &amp; world</p><div>Two</div></body></html>"
    assert ex.extract(html, "text/html; charset=utf-8") == b"T\n\nHello & world\n\nTwo\n"


def test_text_extraction_normalises_newlines_and_charset() -> None:
    assert ex.extract("caf\xe9\r\nx  \r\n\r\n\r\ny".encode("latin-1"), "text/plain; charset=latin-1") == (
        "café\nx\n\ny\n".encode()
    )


def test_unsupported_media_is_refused() -> None:
    with pytest.raises(ex.UnsupportedMedia):
        ex.extract(b"\x89PNG", "image/png")


def test_extractor_digest_covers_library_versions(monkeypatch: pytest.MonkeyPatch) -> None:
    before = ex.extractor_digest()
    monkeypatch.setattr(ex, "version", lambda lib: "0.0.0-test")
    assert ex.extractor_digest() != before
