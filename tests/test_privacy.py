"""No tracked file may carry hidden characters, a real home folder path or a private blocked term.

The same rules as Titrate and its skill library. Blocked terms come from the BLOCKED_TERMS environment variable (a CI
secret) or a gitignored .blocked-terms file, one per line or comma. A failure names the place, never the term, so public
CI logs cannot reveal the list.
"""

import os
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HIDDEN_RANGES = [
    (0x00AD, 0x00AD), (0x061C, 0x061C), (0x180E, 0x180E), (0x200B, 0x200F), (0x2028, 0x202E),
    (0x2060, 0x2064), (0x2066, 0x2069), (0xFE00, 0xFE0D), (0xFEFF, 0xFEFF), (0xE0000, 0xE007F),
]
HIDDEN = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in HIDDEN_RANGES) + "]")
HOME_PATH = re.compile(
    r"(?<![\w])[A-Za-z]:[\\/]+Users[\\/]+([^\\/\s'\"`]+)"
    r"|(?<![\w./:-])/home/([A-Za-z_][\w.-]*)"
    r"|(?<![\w./:-])/Users/([\w.-]+)"
)
PLACEHOLDERS = {"user", "username", "you", "yourname", "your-name", "name", "me", "example", "runner", "public"}


def blocked_terms() -> set[str]:
    raw = os.environ.get("BLOCKED_TERMS", "")
    local = REPO / ".blocked-terms"
    if local.is_file():
        raw += "\n" + local.read_text(encoding="utf-8-sig")
    lines = (line for line in raw.splitlines() if not line.strip().startswith("#"))
    return {term.strip().lower() for line in lines for term in line.split(",") if term.strip()}


def problems(name: str, shown: str, text: str, terms: set[str]) -> list[str]:
    found = []
    if any(term in name.lower() for term in terms):
        found.append(f"{shown}: the path contains a blocked term")
    for number, line in enumerate(text.removeprefix(chr(0xFEFF)).split("\n"), 1):
        if HIDDEN.search(line):
            found.append(f"{shown}:{number}: hidden characters")
        for match in HOME_PATH.finditer(line):
            user = next(group for group in match.groups() if group)
            if user.lower() not in PLACEHOLDERS and user[0].isalnum() and any(c.isalpha() for c in user):
                found.append(f"{shown}:{number}: a personal home folder path")
        if any(term in line.lower() for term in terms):
            found.append(f"{shown}:{number}: a blocked term")
    return found


def test_tracked_files_are_clean():
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, text=True, encoding="utf-8",
                            check=True).stdout
    names = [name for name in listed.split("\0") if name]
    terms = blocked_terms()
    found, checked = [], 0
    for index, name in enumerate(names, 1):
        # A path that holds a term is shown only by its place in `git ls-files`.
        shown = f"tracked file #{index}" if any(term in name.lower() for term in terms) else name
        try:
            text = (REPO / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            text = ""   # a picture, or a file deleted but not committed: its name is still checked
        else:
            checked += 1
        found += problems(name, shown, text, terms)
    assert checked > 0
    assert found == []


def test_the_check_finds_each_problem_and_never_prints_the_term():
    path = "C:" + "\\Users\\" + "somebody\\notes"
    text = f"fine\nhid{chr(0x200B)}den\n{path}\nabout Zebracorp\n/home/user/notes"
    assert problems("a.md", "a.md", text, {"zebracorp"}) == [
        "a.md:2: hidden characters", "a.md:3: a personal home folder path", "a.md:4: a blocked term"]
    assert problems("zebracorp.md", "tracked file #7", "", {"zebracorp"}) == [
        "tracked file #7: the path contains a blocked term"]
