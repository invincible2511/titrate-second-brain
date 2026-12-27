"""tools/release.py sets the version and the changelog, so a release edits nothing by hand."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import release  # noqa: E402

FILES = ["pyproject.toml", "CHANGELOG.md"]
NOTES = "### Added\n\n- A thing. See [the page](https://example.org/).\n"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    pyproject = (release.ROOT / "pyproject.toml").read_text(encoding="utf-8")
    monkeypatch.setattr(release, "ROOT", tmp_path)

    def make(version, unreleased=NOTES):
        (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
        release._write_all(release._version_texts(version))
        (tmp_path / "CHANGELOG.md").write_text(
            f"# Changelog\n\n## [Unreleased]\n\n{unreleased}\n## [8.0.0] - 2029-01-01\n", encoding="utf-8")
        return tmp_path

    return make


def contents(folder):
    return {name: (folder / name).read_bytes() for name in FILES}


def test_cut_releases_the_dev_version(repo):
    folder = repo("8.1.0.dev0")
    assert release.cut("2030-01-02") == "8.1.0" == release.version()
    changelog = (folder / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## [Unreleased]\n\n## [8.1.0] - 2030-01-02\n\n### Added\n\n- A thing." in changelog


@pytest.mark.parametrize("version, unreleased, date, why", [
    ("8.1.0", NOTES, "2030-01-02", "not a dev version"),
    ("8.0.0.dev0", NOTES, "2030-01-02", "already has 8.0.0"),
    ("8.1.0.dev0", "", "2030-01-02", "nothing under Unreleased"),
    ("8.1.0.dev0", "### Added\n\n- A thing with no page.\n", "2030-01-02", "needs a link"),
    ("8.1.0.dev0", NOTES, "8.1.0", "not a date"),
])
def test_cut_refuses_and_changes_nothing(repo, version, unreleased, date, why):
    folder = repo(version, unreleased)
    before = contents(folder)
    with pytest.raises(ValueError, match=why):
        release.cut(date)
    assert contents(folder) == before


def test_start_opens_the_next_version(repo):
    repo("8.1.0")
    release.start("8.2.0")
    assert release.version() == "8.2.0.dev0"


@pytest.mark.parametrize("current, new, why", [
    ("8.1.0", "8.1.0", "not after"),
    ("8.1.0", "8.2", "not a release version"),
    ("8.1.0.dev0", "8.2.0", "not released yet"),
])
def test_start_refuses_and_changes_nothing(repo, current, new, why):
    folder = repo(current)
    before = contents(folder)
    with pytest.raises(ValueError, match=why):
        release.start(new)
    assert contents(folder) == before
