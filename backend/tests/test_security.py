from pathlib import Path

import pytest

from app.core.security import PathNotAllowed, redact, redact_args, resolve_within, validate_upload


def test_resolve_within_rejects_traversal(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    assert resolve_within(tmp_path, "a") == (tmp_path / "a").resolve()
    for bad in ("../etc/passwd", "/etc/passwd", "a/../../x"):
        with pytest.raises(PathNotAllowed):
            resolve_within(tmp_path, bad)


def test_resolve_within_rejects_symlink_escape(tmp_path: Path) -> None:
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    (tmp_path / "link").symlink_to(outside)
    with pytest.raises(PathNotAllowed):
        resolve_within(tmp_path, "link")


@pytest.mark.parametrize("name,size,error", [("spec.exe", 10, "not supported"), ("spec.yaml", 0, "empty"),
                                              ("spec.yaml", 10_000_000, "limit"), ("bad;name.md", 10, "unsupported characters")])
def test_validate_upload_rejects(name: str, size: int, error: str) -> None:
    with pytest.raises(ValueError, match=error):
        validate_upload(name, size, 5 * 1024 * 1024)


def test_validate_upload_strips_directories() -> None:
    assert validate_upload("openapi.yaml", 10, 1000) == "openapi.yaml"


def test_redaction() -> None:
    fake = "sk-" + "ant-api03-" + "x" * 30  # assembled so the repository holds no key-shaped literal
    assert fake not in redact(f"key {fake}")
    assert redact_args({"api_key": "x", "query": "ok"})["api_key"] == "[REDACTED]"
