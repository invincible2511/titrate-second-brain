"""Set the version and the changelog for a release, so neither is edited by hand.

    python tools/release.py start 0.2.0   # after a release: pyproject 0.2.0.dev0
    python tools/release.py cut           # before tagging: pyproject 0.2.0, CHANGELOG dated
"""

from __future__ import annotations

import datetime
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASE = re.compile(r"\d+\.\d+\.\d+")


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def _write_all(texts: dict[str, str]) -> None:
    """Writes only after every new text is built and checked, so a refusal never leaves a half-done release."""
    for name, text in texts.items():
        (ROOT / name).write_text(text, encoding="utf-8", newline="\n")


def version() -> str:
    return tomllib.loads(_read("pyproject.toml"))["project"]["version"]


def _version_texts(new: str) -> dict[str, str]:
    """pyproject.toml with the new version, parsed back to be sure the right line moved."""
    text = re.sub(r'^(version = ")[^"]+(")', rf"\g<1>{new}\g<2>", _read("pyproject.toml"), count=1, flags=re.M)
    if tomllib.loads(text)["project"]["version"] != new:
        raise ValueError("could not set the version in pyproject.toml")
    return {"pyproject.toml": text}


def _key(v: str) -> tuple[int, ...]:
    return tuple(int(n) for n in v.split("."))


def start(new: str) -> None:
    """Open the next version after a release."""
    current = version()
    if not RELEASE.fullmatch(new):
        raise ValueError(f"not a release version: {new}")
    if not RELEASE.fullmatch(current):
        raise ValueError(f"{current} is not released yet; run `cut` and release it first")
    if _key(new) <= _key(current):
        raise ValueError(f"{new} is not after {current}")
    _write_all(_version_texts(f"{new}.dev0"))


def cut(date: str | None = None) -> str:
    """Turn the dev version into the release: the version and the CHANGELOG heading. Returns the version."""
    current = version()
    match = re.fullmatch(r"(\d+\.\d+\.\d+)\.dev\d+", current)
    if not match:
        raise ValueError(f"{current} is not a dev version; run `start` first")
    new = match.group(1)
    changelog = _read("CHANGELOG.md")
    if re.search(rf"^## \[{re.escape(new)}\]", changelog, re.M):
        raise ValueError(f"CHANGELOG.md already has {new}")
    section = re.search(r"^## \[Unreleased\]\n(.*?)(?=^## \[|\Z)", changelog, re.M | re.S)
    if not section or not section.group(1).strip():
        raise ValueError("CHANGELOG.md has nothing under Unreleased")
    added = re.search(r"^### Added\n(.*?)(?=^### |\Z)", section.group(1), re.M | re.S)   # one line per entry
    unlinked = [line for line in (added.group(1).splitlines() if added else []) if line.startswith("- ")
                and "](" not in line]
    if unlinked:
        listed = "\n".join(f"  {line[:80]}" for line in unlinked)
        raise ValueError(f"every Added entry needs a link to its docs page:\n{listed}")
    try:
        date = datetime.date.fromisoformat(date).isoformat() if date else datetime.date.today().isoformat()
    except ValueError:
        raise ValueError(f"not a date (YYYY-MM-DD): {date}") from None
    texts = _version_texts(new)
    texts["CHANGELOG.md"] = changelog.replace("## [Unreleased]\n", f"## [Unreleased]\n\n## [{new}] - {date}\n", 1)
    _write_all(texts)
    return new


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        if args[:1] == ["start"] and len(args) == 2:
            start(args[1])
            print(f"started {args[1]}: pyproject {version()}")
        elif args[:1] == ["cut"] and len(args) in (1, 2):
            new = cut(args[1] if len(args) == 2 else None)
            print(f"cut {new}: commit, push, wait for green CI, then tag v{new}")
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
