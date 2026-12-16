from app.parsers.documents import parse_markdown
from app.parsers.openapi import looks_like_openapi, parse_spec


def test_parse_payments_openapi(repo_root) -> None:
    spec = parse_spec(repo_root / "vendor_examples/payments/openapi.yaml", "doc_test")
    ops = {f"{o['method']} {o['path']}" for o in spec["operations"]}
    assert {"POST /transfers", "GET /transfers/{transfer_id}"} <= ops
    assert not any("cancel" in o for o in ops)  # the deliberate gap
    assert [w["name"] for w in spec["webhooks"]] == ["transfer.updated"]
    assert spec["auth_methods"], "OAuth scheme should be parsed"
    # every operation carries a JSON-pointer evidence id with a source line
    assert all(o["evidence_id"].startswith("openapi:doc_test#/paths/") for o in spec["operations"])


def test_external_refs_are_not_followed(tmp_path) -> None:
    p = tmp_path / "x.yaml"
    p.write_text("openapi: 3.0.0\ninfo: {title: X, version: '1'}\npaths:\n  /a:\n    get:\n      responses:\n        '200':\n"
                 "          content:\n            application/json:\n              schema: {$ref: 'https://evil.example/s.json'}\n")
    spec = parse_spec(p, "doc_x")
    assert any("external" in w.lower() or "ref" in w.lower() for w in spec["warnings"])


def test_looks_like_openapi(repo_root) -> None:
    assert looks_like_openapi(repo_root / "vendor_examples/crm/openapi.yaml")
    assert not looks_like_openapi(repo_root / "vendor_examples/crm/synchronization.md")


def test_markdown_sections_have_line_ranges() -> None:
    doc = parse_markdown("# Title\n\nIntro\n\n## Cancel\nTransfers cannot be cancelled.\n")
    sec = next(s for s in doc["sections"] if s["heading"] == "Cancel")
    assert sec["line_start"] == 5 and "cannot be cancelled" in sec["text"]
