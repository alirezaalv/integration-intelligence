"""Fail if likely secrets or local data are tracked by git (or present outside ignored paths)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [re.compile(p) for p in (r"sk-ant-[A-Za-z0-9_\-]{20,}", r"sk-[A-Za-z0-9]{32,}", r"AKIA[0-9A-Z]{16}", r"ghp_[A-Za-z0-9]{30,}",
                                     r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----", r"xox[bap]-[A-Za-z0-9-]{20,}")]
FORBIDDEN = [re.compile(p) for p in (r"(^|/)\.env$", r"\.db$", r"\.sqlite3?$", r"(^|/)data/", r"(^|/)node_modules/", r"(^|/)\.venv/",
                                      r"(^|/)chroma/", r"(^|/)uploads/")]


def main() -> int:
    files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True,
                           check=True).stdout.splitlines()
    problems = []
    for f in files:
        if any(p.search(f) for p in FORBIDDEN) and not f.endswith(".gitkeep"):
            problems.append(f"{f}: local data or dependency directory would be committed")
            continue
        path = ROOT / f
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        for p in PATTERNS:
            if p.search(text):
                problems.append(f"{f}: matches secret pattern {p.pattern[:20]}…")
    for line in problems:
        print(line)
    print(f"scanned {len(files)} files: {'OK' if not problems else f'{len(problems)} problem(s)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
