import os
from pathlib import Path

import pytest

from second_brain import cli
from second_brain import settings as cfgmod
from second_brain.api import Memory, import_notes
from second_brain.settings import GLOBAL
from second_brain.store import Store

PROJECT = "github.com/o/r"


@pytest.fixture
def other(tmp_path):
    """Another memory folder, written through the same store code."""
    data = tmp_path / "other"
    cfg = cfgmod.Config(data_dir=data, min_free_gb=0, warn_free_gb=0, refresh_seconds=0)
    s = Store(cfg)
    try:
        old = s.write(GLOBAL, "Port is 8080", "quokka port 8080", {"type": "decision"})
        s.write(GLOBAL, "Port is 9090", "quokka port 9090", {"supersedes": [old["id"]]})
        s.write(PROJECT, "Deploy steps", "numbat deploy", {"tags": ["ops"]})
    finally:
        s.close()
    old_time = 1_600_000_000_000_000_000
    for p in (data / "notes").rglob("*.md"):
        os.utime(p, ns=(old_time, old_time))
    return data


def tree(root):
    return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_import_copies_the_notes_and_indexes_them(other, make_cfg):
    cfg = make_cfg()
    out = import_notes(cfg, other)
    assert (out["copied"], out["unchanged"], out["conflicts"], out["skipped"]) == (3, 0, [], [])
    assert out["indexed"]["added"] == 3
    mem = Memory(cfg)
    try:
        assert mem.store.counts() == {GLOBAL: 2, PROJECT: 1}
        assert [h["title"] for h in mem.search("numbat", namespaces=[PROJECT])["results"]] == ["Deploy steps"]
        # recent keeps the order the notes had: their modification times come along
        assert all(i["modified"].startswith("2020-09-13") for i in mem.store.list([GLOBAL, PROJECT])["items"])
    finally:
        mem.close()


def test_import_never_changes_the_source(other, make_cfg):
    before = tree(other)
    import_notes(make_cfg(), other)
    import_notes(make_cfg(), other)
    assert tree(other) == before


def test_superseded_notes_stay_hidden_after_the_move(other, make_cfg):
    cfg = make_cfg()
    import_notes(cfg, other)
    mem = Memory(cfg)
    try:
        assert [h["title"] for h in mem.search("quokka port")["results"]] == ["Port is 9090"]
        newer = next(cfg.write_dir(GLOBAL).glob("*port-is-9090.md")).read_text(encoding="utf-8")
        older_id = next(h["id"] for h in mem.search("quokka", include_superseded=True)["results"]
                        if h["title"] == "Port is 8080")
        assert older_id in newer
    finally:
        mem.close()
    assert older_id not in next((other / "notes" / GLOBAL).glob("*port-is-9090.md")).read_text(encoding="utf-8")


def test_running_it_again_adds_no_duplicates(other, make_cfg):
    cfg = make_cfg()
    import_notes(cfg, other)
    files = tree(cfg.data_dir / "notes")
    out = import_notes(cfg, other)
    assert (out["copied"], out["unchanged"], out["conflicts"]) == (0, 3, [])
    assert out["indexed"] == {"added": 0, "changed": 0, "removed": 0, "warnings": 0}
    assert tree(cfg.data_dir / "notes") == files


def test_a_different_note_with_the_same_name_is_kept_and_reported(other, make_cfg):
    cfg = make_cfg()
    name = next((other / "notes" / GLOBAL).glob("*port-is-8080.md")).name
    mine = cfg.write_dir(GLOBAL) / name
    mine.parent.mkdir(parents=True)
    mine.write_text("# Mine\nmy own note\n", encoding="utf-8")
    out = import_notes(cfg, other)
    assert out["copied"] == 2 and out["conflicts"] == [f"{GLOBAL}/{name}"]
    assert mine.read_text(encoding="utf-8") == "# Mine\nmy own note\n"


def test_folders_that_are_not_namespaces_are_skipped_and_named(other, make_cfg):
    (other / "notes" / "My Notes").mkdir()
    (other / "notes" / "My Notes" / "x.md").write_text("# X\n", encoding="utf-8")
    (other / "notes" / "loose.md").write_text("# Loose\n", encoding="utf-8")
    out = import_notes(make_cfg(), other)
    assert out["copied"] == 3 and len(out["skipped"]) == 2
    assert any("My Notes" in s for s in out["skipped"]) and any("loose.md" in s for s in out["skipped"])


def test_only_a_memory_folder_is_accepted(tmp_path, other, make_cfg):
    cfg = make_cfg()
    (tmp_path / "plain").mkdir()
    (tmp_path / "notes-only" / "notes" / "other").mkdir(parents=True)
    (tmp_path / "file.md").write_text("# x\n", encoding="utf-8")
    for path in (tmp_path / "plain", tmp_path / "notes-only", tmp_path / "file.md", tmp_path / "missing",
                 other / "notes"):
        with pytest.raises(ValueError, match="not a memory folder"):
            import_notes(cfg, path)
    Store(cfg).close()
    with pytest.raises(ValueError, match="already this memory store"):
        import_notes(cfg, cfg.data_dir)
    assert not (cfg.data_dir / "notes").exists()


def test_import_beside_a_running_writer_copies_and_leaves_indexing_to_it(other, make_cfg, store_for):
    cfg = make_cfg()
    writer = store_for(cfg)
    out = import_notes(cfg, other)
    assert out["copied"] == 3 and "error" in out["indexed"]
    writer.refresh(force=True)
    assert writer.counts() == {GLOBAL: 2, PROJECT: 1}


def test_cli_import_reports_counts(other, make_cfg, capsys):
    make_cfg()
    assert cli.main(["import", str(other)]) == 0
    out = capsys.readouterr().out
    assert "copied        3" in out and "already here  0" in out and "Index: 3 added" in out
    assert cli.main(["import", str(other)]) == 0
    assert "copied        0" in capsys.readouterr().out


def test_cli_import_refuses_a_wrong_folder(tmp_path, make_cfg, capsys):
    make_cfg()
    assert cli.main(["import", str(tmp_path)]) == 1
    assert "not a memory folder" in capsys.readouterr().err


def test_namespaces_no_folder_maps_to_are_named_with_a_hint(other, make_cfg, capsys):
    s = Store(cfgmod.Config(data_dir=other, min_free_gb=0, warn_free_gb=0, refresh_seconds=0))
    try:
        s.write("myapp", "Named project", "wombat", {})
        s.write("path:/home/me/scratch", "Path project", "wombat", {})
    finally:
        s.close()
    out = import_notes(make_cfg(), other)
    assert out["unmatched"] == ["myapp", "path:/home/me/scratch"]  # global and github.com/o/r resolve on their own
    assert import_notes(make_cfg('[memory.projects.myapp]\nmatch = ["github.com/me/myapp"]\n'), other)["unmatched"] == [
        "path:/home/me/scratch"]
    make_cfg()
    assert cli.main(["import", str(other)]) == 0
    printed = capsys.readouterr().out
    assert "search will not find their notes: myapp, path:/home/me/scratch" in printed
    assert "copy their [memory.projects.<name>] tables" in printed


def test_import_counts_a_copy_whose_temp_file_cannot_be_removed(other, make_cfg, monkeypatch):
    real = Path.unlink

    def unlink(self, missing_ok=False):
        if self.name.startswith(".kmcp-"):
            raise PermissionError(13, "in use by another process", str(self))
        return real(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    out = import_notes(make_cfg(), other)
    assert (out["copied"], out["skipped"]) == (3, [])


# Restoring a backup

@pytest.fixture
def backed_up(make_cfg, tmp_path):
    """This memory, with a vault of the user's own beside it, just backed up."""
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "Quokka.md").write_text("quokka from the vault\n", encoding="utf-8")
    cfg = make_cfg(f"\n[memory.projects.global]\nsources = ['{vault}']\n")
    mem = Memory(cfg)
    try:
        old = mem.write("Port is 8080", "quokka port 8080", global_note=True)
        mem.write("Port is 9090", "quokka port 9090", global_note=True, supersedes=[old["id"]])
        mem.store.backup()
    finally:
        mem.close()
    return cfg


def titles(cfg):
    mem = Memory(cfg)
    try:
        return sorted(r["title"] for r in mem.search("quokka")["results"])
    finally:
        mem.close()


def test_a_backup_puts_lost_notes_back_where_they_were(backed_up):
    before = tree(backed_up.data_dir / "notes")
    [lost] = (backed_up.data_dir / "notes").rglob("*9090.md")
    lost.unlink()
    assert titles(backed_up) == ["Port is 8080", "Quokka"]
    out = import_notes(backed_up, backed_up.backup_dir)
    assert (out["copied"], out["unchanged"], out["conflicts"], out["skipped"]) == (1, 1, [], [])
    assert tree(backed_up.data_dir / "notes") == before and titles(backed_up) == ["Port is 9090", "Quokka"]


def test_a_backup_restores_on_a_new_computer(backed_up, tmp_path):
    # the replaced note stays hidden there, and the user is told about the folder that was theirs
    (tmp_path / "vault" / "Quokka.md").unlink()
    (tmp_path / "vault").rmdir()
    new = cfgmod.Config(data_dir=tmp_path / "new", min_free_gb=0, warn_free_gb=0, refresh_seconds=0)
    out = import_notes(new, backed_up.backup_dir)
    assert out["copied"] == 2 and titles(new) == ["Port is 9090"]
    [told] = out["skipped"]
    assert "your own folder" in told and "vault" in told


def test_a_note_saved_since_the_last_full_backup_is_restored_too(make_cfg, tmp_path, store_for):
    cfg = make_cfg()
    s = store_for(cfg)
    s.write(GLOBAL, "Before", "wombat", {})
    s.backup()
    s.write(PROJECT, "First note of a new project", "quokka", {})   # copied at once, but no backup has run since
    s.close()
    into = cfgmod.Config(data_dir=tmp_path / "new", min_free_gb=0, warn_free_gb=0, refresh_seconds=0)
    out = import_notes(into, cfg.backup_dir)
    assert (out["copied"], out["skipped"]) == (2, [])
    folders = {p.parent for p in (into.data_dir / "notes").rglob("*.md")}
    assert folders == {into.write_dir(GLOBAL), into.write_dir(PROJECT)}


@pytest.mark.parametrize("manifest", [None, "{}"])
def test_copies_without_an_entry_in_the_manifest_are_restored(make_cfg, tmp_path, store_for, manifest):
    cfg = make_cfg()
    s = store_for(cfg)
    s.write(GLOBAL, "Only copied as it was saved", "wombat", {})
    s.close()
    path = cfg.backup_dir / "notes" / "MANIFEST.json"
    path.unlink()
    if manifest:
        path.write_text(manifest, encoding="utf-8")
    into = cfgmod.Config(data_dir=tmp_path / "new", min_free_gb=0, warn_free_gb=0, refresh_seconds=0)
    assert import_notes(into, cfg.backup_dir)["copied"] == 1
    assert len(list(into.write_dir(GLOBAL).glob("*.md"))) == 1


@pytest.mark.parametrize("newer", ["one", "two"])
def test_of_two_computers_copies_the_newest_version_is_restored(make_cfg, tmp_path, store_for, newer):
    base = make_cfg().backup_dir
    for name in ("one", "two"):
        cfg = cfgmod.Config(data_dir=tmp_path / name, backup_dir=base, min_free_gb=0, warn_free_gb=0, refresh_seconds=0)
        note = cfg.write_dir(GLOBAL) / "deploy.md"
        note.parent.mkdir(parents=True)
        note.write_text(f"# Deploy\n{name}\n", encoding="utf-8")
        when = 2_000_000_000 if name == newer else 1_000_000_000
        os.utime(note, (when, when))
        s = store_for(cfg)
        s.backup()
        s.close()
    into = cfgmod.Config(data_dir=tmp_path / "new", min_free_gb=0, warn_free_gb=0, refresh_seconds=0)
    out = import_notes(into, base)
    assert (out["copied"], out["conflicts"]) == (1, [])
    assert newer in (into.write_dir(GLOBAL) / "deploy.md").read_text(encoding="utf-8")


def test_a_link_out_of_the_folder_is_not_imported(other, make_cfg, tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("key", encoding="utf-8")
    try:
        (other / "notes" / GLOBAL / "linked.md").symlink_to(secret)
    except OSError:
        pytest.skip("links need a right this user does not have")
    out = import_notes(make_cfg(), other)
    assert out["copied"] == 3 and any("linked.md: a link that leads out" in s for s in out["skipped"])
