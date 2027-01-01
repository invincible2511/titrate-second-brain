"""Paths for people, and file writes that never leave half a file."""

import os
import threading
from pathlib import Path

import pytest

from second_brain import files


def test_plain_path_strips_extended_prefix_only():
    prefix = chr(92) * 2 + "?" + chr(92)
    assert files.plain_path(prefix + os.path.join("C:", "x", "SKILL.md")) == os.path.join("C:", "x", "SKILL.md")
    assert files.plain_path("/opt/SKILL.md") == "/opt/SKILL.md"


def test_display_path_shortens_home_only_on_a_folder_boundary(monkeypatch, tmp_path):
    home = tmp_path / "al"
    monkeypatch.setattr(files.Path, "home", lambda: home)
    assert files.display_path(home / "x" / "SKILL.md") == "~" + os.sep + os.path.join("x", "SKILL.md")
    sibling = tmp_path / "alice" / "SKILL.md"
    assert files.display_path(sibling) == str(sibling)


def test_display_path_never_shortens_with_a_root_home(monkeypatch):
    monkeypatch.setattr(files.Path, "home", lambda: Path(os.sep))
    assert files.display_path(os.path.join(os.sep, "opt", "SKILL.md")) == os.path.join(os.sep, "opt", "SKILL.md")


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses to replace a file that is being read")
def test_write_atomic_waits_for_a_reader(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text("old", encoding="utf-8")
    reader = path.open(encoding="utf-8")
    threading.Timer(0.1, reader.close).start()
    files.write_atomic(path, "new")
    assert path.read_text(encoding="utf-8") == "new" and list(tmp_path.iterdir()) == [path]


def test_write_atomic_keeps_line_endings_and_creates_private_files_private(tmp_path):
    path = tmp_path / "seen.json"
    files.write_atomic(path, "a\nb\r\n", newline="")
    assert path.read_bytes() == b"a\nb\r\n"
    files.write_atomic(path, "a\n")
    assert path.read_bytes() == b"a" + os.linesep.encode()
    if os.name == "nt":
        return
    old = os.umask(0o022)
    try:
        assert path.stat().st_mode & 0o777 == 0o600
        path.chmod(0o644)
        files.write_atomic(path, "{}")
        assert path.stat().st_mode & 0o777 == 0o644   # an existing file's mode is the user's to change
    finally:
        os.umask(old)


@pytest.mark.skipif(os.name != "nt", reason="only Windows has endings to try")
def test_a_long_path_is_listed_once_and_again_when_it_changed(tmp_path, monkeypatch):
    listed, real = [], os.listdir
    monkeypatch.setattr(files.os, "listdir", lambda folder: listed.append(folder) or real(folder))
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "gone"), str(tmp_path)]))
    monkeypatch.setenv("PATHEXT", ".COM;.EXE")
    assert files.which("claude") is files.which("codex") is None and listed == [str(tmp_path)]
    (tmp_path / "Claude.EXE").write_text("x", encoding="utf-8")
    os.utime(tmp_path, ns=(1, 1))
    assert files.which("claude") and len(listed) == 2


@pytest.mark.skipif(os.name != "nt", reason="only Windows has endings to try")
def test_a_folder_that_cannot_be_listed_is_still_searched(tmp_path, monkeypatch):
    def refuse(folder):
        raise PermissionError(folder)

    (tmp_path / "claude.exe").write_text("x", encoding="utf-8")
    monkeypatch.setattr(files.os, "listdir", refuse)
    assert files.which("claude", path=str(tmp_path))
