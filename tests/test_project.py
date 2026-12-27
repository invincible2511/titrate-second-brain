"""Which project file counts. A cloned repository is untrusted, and so is a folder anyone may write to."""

import os
from pathlib import Path

import pytest

from second_brain import cli, config, doctor, owner, project


@pytest.fixture
def repo(tmp_path, monkeypatch):
    folder = tmp_path / "repo"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return folder


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def test_the_nearest_project_file_wins(repo):
    write(repo / "titrate.toml", "x = 1\n")
    write(repo / "sub" / "titrate.toml", "x = 2\n")
    (repo / "sub" / "deep").mkdir()
    assert project.find_project(repo / "sub" / "deep") == (repo / "sub" / "titrate.toml").resolve()
    assert project.find_project(repo) == (repo / "titrate.toml").resolve()


def test_our_own_file_name_counts_before_titrates(repo):
    write(repo / "titrate.toml", '[memory]\nnotes = "theirs"\n')
    assert project.read_notes(project.find_project(repo)) == "theirs"
    write(repo / "second-brain.toml", '[memory]\nnotes = "ours"\n')
    assert project.read_notes(project.find_project(repo)) == "ours" and project.file_in(repo) == repo / "second-brain.toml"
    write(repo / "sub" / "titrate.toml", '[memory]\nnotes = "nearer"\n')
    assert project.read_notes(project.find_project(repo / "sub")) == "nearer"


def test_no_project_file_is_none(repo):
    assert project.find_project(repo) is None


def test_the_settings_folder_of_titrate_is_no_project(repo, monkeypatch):
    write(repo / "titrate.toml", "x = 1\n")
    monkeypatch.setattr(project, "settings_path", lambda: repo / "titrate.toml")   # as when Titrate runs this engine
    assert project.find_project(repo) is None


@pytest.mark.parametrize("text", [
    "[memory",                                       # not TOML
    "memory = 3\n",                                  # wrong type
    "x = " + "[" * 5000 + "]" * 5000 + "\n",         # deeply nested
    '[memory]\nnotes = "docs"\n# ' + "x" * project.MAX_BYTES,
])
def test_a_broken_or_hostile_project_file_names_no_notes(repo, text):
    write(repo / "titrate.toml", text)
    assert project.read_notes(repo / "titrate.toml") is None
    assert cli.main(["doctor"]) == 0


def test_a_file_that_is_not_utf8_names_no_notes(repo):
    (repo / "titrate.toml").write_bytes(b'[memory]\nnotes = "\xff"\n')
    assert project.read_notes(repo / "titrate.toml") is None


# Only the user's own project file counts: anyone may create files in a shared folder above a project

OTHER = "owned by another user" + project.TRUST_HINT


def test_a_file_at_a_drive_root_is_never_looked_at(repo, monkeypatch):
    looked, real = [], os.lstat
    monkeypatch.setattr(project.os, "lstat", lambda p, *a, **k: looked.append(Path(p)) or real(p, *a, **k))
    assert project.find_project(repo) is None
    files = [p for p in looked if p.name == 'titrate.toml']
    assert files and all(p.parent.parent != p.parent for p in files)   # never <root>/titrate.toml


@pytest.fixture
def volume(tmp_path, monkeypatch):
    """tmp_path/vol as a mount point: another file system from tmp_path."""
    vol = (tmp_path / "vol").resolve()
    (vol / "proj").mkdir(parents=True)
    monkeypatch.setattr(project, "_dev", lambda f: 2 if f == vol or vol in f.parents else 1)
    return vol


def test_a_file_past_a_mount_point_is_ignored_and_named(volume, monkeypatch, capsys):
    above = volume.parent / "titrate.toml"
    write(above, 'x = 1\n[memory]\nnotes = "notes"\n')
    assert project.find_project(volume / "proj") is None
    assert project.skipped_projects(volume / "proj")[0] == (above, project.PAST_MOUNT)
    monkeypatch.chdir(volume / "proj")
    assert doctor.report()["project"] is None and cli.main(["doctor"]) == 0
    assert f"Not using {above}: {project.PAST_MOUNT}" in capsys.readouterr().out


def test_a_repo_that_is_itself_a_mount_point_keeps_its_file(volume):
    # docker -v $PWD:/workspace, a devcontainer, a repo at the root of its own volume
    write(volume / "titrate.toml", 'x = 1\n')
    assert project.find_project(volume) == volume / "titrate.toml"
    assert project.find_project(volume / "proj") == volume / "titrate.toml"


def test_a_file_another_user_owns_is_ignored(repo, monkeypatch):
    write(repo / "titrate.toml", 'x = 1\n')
    write(repo / "sub" / "titrate.toml", 'x = 2\n')
    sub = (repo / "sub").resolve()
    monkeypatch.setattr(owner, "owner_is_me", lambda p: Path(p) != sub / "titrate.toml")
    assert project.find_project(sub) == (repo / "titrate.toml").resolve()
    assert project.skipped_projects(sub) == [(sub / "titrate.toml", OTHER)]
    assert doctor.report(start=sub)["project_files_not_used"][0]["reason"] == OTHER
    monkeypatch.setattr(owner, "owner_is_me", lambda p: Path(p) != sub)   # the folder, not the file
    assert project.find_project(sub) == (repo / "titrate.toml").resolve()
    monkeypatch.setattr(owner, "owner_is_me", lambda p: False)
    assert project.find_project(sub) is None


def test_the_home_folders_own_file_applies_but_none_above_it():
    home = Path.home().resolve()   # the test's own home folder
    (home / "proj" / "app").mkdir(parents=True)
    write(home.parent / "titrate.toml", 'x = 2\n')
    assert project.find_project(home / "proj") is None
    assert project.skipped_projects(home / "proj")[0] == (home.parent / "titrate.toml", project.ABOVE_HOME)
    write(home / "titrate.toml", 'x = 1\n')
    assert project.find_project(home / "proj" / "app") == home / "titrate.toml"
    write(home / "proj" / "titrate.toml", 'x = 2\n')   # a nested project still wins
    assert project.find_project(home / "proj" / "app") == home / "proj" / "titrate.toml"
    assert project.skipped_projects(home / "proj" / "app") == []


def test_a_folder_in_trusted_projects_skips_only_the_owner_check(repo, volume, monkeypatch):
    write(repo / "titrate.toml", 'x = 1\n')
    (repo / "app").mkdir()
    monkeypatch.setattr(owner, "owner_is_me", lambda p: False)   # a share whose owners cannot be confirmed
    assert project.find_project(repo / "app") is None
    write(repo / "app" / "titrate.toml", f"trusted_projects = ['{repo}']\n")   # a project file cannot trust itself
    assert project.find_project(repo / "app") is None
    (repo / "app" / "titrate.toml").unlink()
    config.save_settings({"trusted_projects": [str(repo.parent), "relative/folder"]})
    assert project.find_project(repo / "app") == (repo / "titrate.toml").resolve()
    write(volume.parent / "titrate.toml", 'x = 1\n')   # trusted, but still never past a mount point
    assert project.find_project(volume / "proj") is None
    assert config.trusted_projects()[1] == ["trusted_projects: 'relative/folder' is not an absolute folder"]
    assert "Settings: ignoring trusted_projects: 'relative/folder'" in doctor.render(doctor.report(start=repo))


def test_trusted_projects_are_checked_and_saved_back_exactly():
    folder = "\\\\wsl.localhost\\Ubuntu\\home\\me\\work" if os.name == "nt" else "/srv/team"
    share = "//nas/team"
    assert config.parse_trusted([folder, share, "~/work"])[1] == []
    roots = ["C:\\", "D:/"] if os.name == "nt" else ["/"]
    assert all(p.endswith("is a drive or file system root") for p in config.parse_trusted(roots)[1])
    assert len(config.parse_trusted(roots)[1]) == len(roots)
    assert config.parse_trusted("/srv")[1] == ["trusted_projects must be a list of folders"]
    assert len(config.parse_trusted(["", 3, "x\ny"])[1]) == 3
    config.save_settings({"packs": ["teacher"], "trusted_projects": [folder, share]})
    assert config.load_settings() == {"packs": ["teacher"], "trusted_projects": [folder, share]}


def test_the_skip_reasons_tell_a_share_and_a_drive_without_owners_from_another_user(tmp_path, monkeypatch):
    monkeypatch.setattr(owner, "owner_is_me", lambda p: False)
    if os.name == "nt":
        assert owner.not_owned_why(Path("\\\\nas\\team\\proj\\titrate.toml")) == owner.REMOTE
        assert owner.not_owned_why(tmp_path) == owner.OTHER
        monkeypatch.setattr(owner, "_windows_owner", lambda p: None)   # FAT and exFAT record none
        assert owner.not_owned_why(tmp_path) == owner.NO_OWNER
        return
    mounts = tmp_path / "mounts"
    mounts.write_text(f"/dev/sda1 / ext4 rw 0 0\nnas:/team {tmp_path}/my\\040nas nfs4 rw 0 0\n"
                      f"/dev/sdb1 {tmp_path}/usb vfat rw 0 0\nC:\\134 /mnt/c 9p rw 0 0\n", encoding="utf-8")
    monkeypatch.setattr(owner, "MOUNTS", str(mounts))
    assert owner.not_owned_why(tmp_path / "my nas" / "proj") == owner.REMOTE
    assert owner.not_owned_why(Path("/mnt/c/work")) == owner.REMOTE
    assert owner.not_owned_why(tmp_path / "usb" / "proj") == owner.NO_OWNER
    assert owner.not_owned_why(tmp_path / "usbstick") == owner.OTHER


def test_the_two_walks_of_one_prompt_share_one_check(repo, monkeypatch):
    monkeypatch.setattr(project, "VERDICT_SECONDS", 2.0)
    write(repo / "titrate.toml", 'x = 1\n')
    calls, real = [], project._check
    monkeypatch.setattr(project, "_check", lambda *a: calls.append(a) or real(*a))
    assert project.find_project(repo) and project.find_project(repo)
    assert len(calls) == 1
    write(repo / "new.toml", 'x = 2\n')
    os.replace(repo / "new.toml", repo / "titrate.toml")   # a replaced file is checked again at once
    assert project.find_project(repo) and len(calls) == 2
