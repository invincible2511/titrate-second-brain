"""The docs say what the code does: every command shown parses, and the generated and listed parts are complete."""

import re
import shlex
import sys
from pathlib import Path

import pytest

from second_brain.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
PAGES = sorted(DOCS.rglob("*.md"))


def name(page: Path) -> str:
    return page.relative_to(DOCS).as_posix()


def test_the_command_reference_matches_the_code():
    sys.path.insert(0, str(ROOT / "tools"))
    import build_cli_docs

    page = (DOCS / "reference" / "commands.md").read_text(encoding="utf-8")
    assert page == build_cli_docs.render(), "run: python tools/build_cli_docs.py"


def shown_commands() -> list[str]:
    """Every `second-brain ...` line in a code block, and every one in a sentence that has more than the name."""
    found = set()
    for page in [*PAGES, ROOT / "README.md"]:
        text = page.read_text(encoding="utf-8")
        if page.name == "commands.md":   # generated, and full of placeholders
            continue
        for block in re.findall(r"```(?:bash|powershell)\n(.*?)```", text, re.S):
            found |= {line.strip() for line in block.splitlines() if line.strip().startswith(("second-brain ", "npx titrate-second-brain "))}
        found |= set(re.findall(r"`(second-brain [^`]+)`", re.sub(r"```.*?```", "", text, flags=re.S)))
    return sorted(found - {"second-brain read", "second-brain read get"})   # named in a sentence, without what they need


@pytest.mark.parametrize("line", shown_commands())
def test_every_command_in_the_docs_is_one_the_program_takes(line):
    words = shlex.split(re.sub(r"\s<\s\S+$", "", line), comments=True)
    args = build_parser().parse_args(words[2:] if words[0] == "npx" else words[1:])
    assert args.command


def test_every_page_is_in_the_navigation():
    nav = set(re.findall(r"slug: '([^']+)'", (ROOT / "web" / "site.mjs").read_text(encoding="utf-8")))
    assert {name(p).removesuffix(".md") for p in PAGES} - {"index"} == nav


def test_every_page_has_its_own_search_description():
    seen = {}
    for page in PAGES:
        about = re.search(r'^description: "(.*)"$', page.read_text(encoding="utf-8").split("---\n")[1], re.M)
        assert about, f"{name(page)} needs a description"
        assert 80 <= len(about[1]) <= 160, f"{name(page)}: search engines show about 160 characters, this has {len(about[1])}"
        assert '"' not in about[1] and about[1] not in seen, f"{name(page)}: a quote, or the same as {seen.get(about[1])}"
        seen[about[1]] = name(page)


def test_the_connect_and_settings_pages_name_every_tool(tmp_path):
    from second_brain.connect import mcp_targets

    for page in (DOCS / "guides" / "connect-your-tools.md", DOCS / "reference" / "settings.md"):
        text = page.read_text(encoding="utf-8")
        for tool in [t["tool"] for t in mcp_targets(tmp_path, "second-brain")] + ["Claude Code", "Codex"]:
            assert tool.replace("(Copilot)", "(GitHub Copilot)") in text, f"{page.name}: {tool}"


def test_the_docs_give_the_real_token_costs():
    from second_brain.doctor import MEMORY_SAMPLE, mcp_tokens, tokens
    from second_brain.hooks import MEMORY_NOTICE, memory_line

    how = (DOCS / "concepts" / "how-it-works.md").read_text(encoding="utf-8")
    assert f"about {round(mcp_tokens(), -1)}" in how
    assert f"about {tokens(memory_line(*MEMORY_SAMPLE))}, plus {tokens(MEMORY_NOTICE)}" in how
