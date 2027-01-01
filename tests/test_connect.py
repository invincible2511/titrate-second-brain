import json
import os
import subprocess

import pytest

from second_brain import cli, config, connect, doctor

EXE = "/opt/second-brain/bin/second-brain"
CODEX = "/fake/bin/codex"


@pytest.fixture
def home(tmp_path, monkeypatch):
    # Fake home, config, cache and app folders and an empty PATH: nothing here touches this machine's tools.
    home = tmp_path / "home"
    home.mkdir()
    for var in ("APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(tmp_path / "appconfig"))
    for var in ("LOCALAPPDATA", "XDG_CACHE_HOME"):
        monkeypatch.setenv(var, str(tmp_path / "cache"))
    for var in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(connect.Path, "home", lambda: home)
    return home


@pytest.fixture
def codex(home, monkeypatch):
    # A fake `codex` command on PATH that edits config.toml in CODEX_HOME as the real one does; set "fail" to break it.
    fake = {"calls": [], "fail": False}

    def run(cmd, env=None, **kwargs):
        fake["calls"].append(cmd)
        if fake["fail"]:
            return subprocess.CompletedProcess(cmd, 1, "", "could not write config.toml")
        path = connect.Path(env["CODEX_HOME"]) / "config.toml"
        if cmd[2] == "add":
            path.write_text(f'[mcp_servers.second-brain]\ncommand = {json.dumps(cmd[5])}\nargs = ["mcp"]\n', "utf-8")
        else:
            path.write_text("", "utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(connect, "which", lambda name: CODEX if name == "codex" else None)
    monkeypatch.setattr(connect.subprocess, "run", run)
    return fake


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def a_note(folder, name="n"):
    path = folder / "notes" / "global" / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# Wombat facts\nThey dig.\n", encoding="utf-8")


def our_hooks(settings):
    return [h for g in settings.get("hooks", {}).get("UserPromptSubmit", []) for h in g["hooks"] if h.get("args") == connect.HOOK_ARGS]


def test_connect_adds_hook_and_mcp_only_for_installed_tools(home):
    (home / ".claude").mkdir()
    (home / ".cursor").mkdir()
    changes = connect.connect(home, EXE, hook=True, mcp=True)
    statuses = {(c["tool"], c["kind"]): c["status"] for c in changes}
    assert statuses[("Claude Code", "hook")] == "added"
    assert statuses[("Cursor", "mcp")] == "added"
    assert statuses[("Claude Code", "mcp-cli")] == "skipped"                 # no claude command on PATH here
    assert not (home / ".gemini").exists()                             # tools that are not installed stay untouched
    hook = our_hooks(read(home / ".claude" / "settings.json"))
    assert hook == [{"type": "command", "command": EXE, "args": ["hook", "claude-code"], "timeout": connect.HOOK_TIMEOUT}]
    assert read(home / ".cursor" / "mcp.json") == {"mcpServers": {"second-brain": {"command": EXE, "args": ["mcp"]}}}
    assert not config.settings_path().exists()   # connecting needs no settings


def test_existing_settings_are_kept_and_backed_up(home):
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir()
    original = {"model": "x", "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "other"}]}]}}
    settings.write_text(json.dumps(original), encoding="utf-8")
    change = connect.add_claude_hook(home, EXE)
    data = read(settings)
    assert data["model"] == "x"
    assert data["hooks"]["UserPromptSubmit"][0] == original["hooks"]["UserPromptSubmit"][0]
    assert len(our_hooks(data)) == 1
    assert read(connect.Path(change["backup"])) == original


def test_connect_twice_adds_nothing_new(home):
    (home / ".claude").mkdir()
    connect.connect(home, EXE, hook=True, mcp=False)
    second = connect.connect(home, EXE, hook=True, mcp=False)
    assert second[0]["status"] == "already there"
    assert len(our_hooks(read(home / ".claude" / "settings.json"))) == 1
    assert len(config.load_manifest()["changes"]) == 1


def test_files_that_are_not_plain_json_are_never_rewritten(home):
    path = home / ".cursor" / "mcp.json"
    path.parent.mkdir()
    path.write_text('// my notes\n{"mcpServers": {}}', encoding="utf-8")
    [change] = [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "Cursor"]
    assert change["status"] == "skipped" and "not plain JSON" in change["reason"]
    assert json.loads(change["paste"]) == {"mcpServers": {"second-brain": {"command": EXE, "args": ["mcp"]}}}
    assert path.read_text(encoding="utf-8").startswith("// my notes")


def test_opencode_jsonc_is_left_alone(home):
    folder = home / ".config" / "opencode"
    folder.mkdir(parents=True)
    (folder / "opencode.jsonc").write_text("{}", encoding="utf-8")
    [change] = [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "OpenCode"]
    assert change["status"] == "skipped" and not (folder / "opencode.json").exists()


def test_opencode_gets_its_own_entry_shape(home):
    (home / ".config" / "opencode").mkdir(parents=True)
    connect.connect(home, EXE, hook=False, mcp=True)
    data = read(home / ".config" / "opencode" / "opencode.json")
    assert data == {"mcp": {"servers": {"second-brain": {"type": "local", "command": [EXE, "mcp"]}}}}


def test_uninstall_removes_only_our_entries_and_keeps_later_edits(home):
    (home / ".claude").mkdir()
    (home / ".cursor").mkdir()
    config.save_settings({"memory": {"fade_days": 90}})
    a_note(config.config_dir() / "memory")
    connect.connect(home, EXE, hook=True, mcp=True)
    cursor = home / ".cursor" / "mcp.json"
    data = read(cursor)
    data["mcpServers"]["mine"] = {"command": "mine"}               # the user edits the file after install
    cursor.write_text(json.dumps(data), encoding="utf-8")
    report = connect.uninstall(delete_data=False)
    assert read(cursor) == {"mcpServers": {"mine": {"command": "mine"}}}
    assert read(home / ".claude" / "settings.json") == {}
    assert any(line.startswith("Kept your 1 note in ") for line in report)
    assert config.settings_path().exists() and not config.manifest_path().exists()


def test_uninstall_can_delete_everything(home):
    (home / ".claude").mkdir()
    connect.connect(home, EXE, hook=True, mcp=False)
    connect.uninstall(delete_data=True)
    assert not config.config_dir().exists()


def test_uninstall_says_when_files_in_use_stay_behind(home, monkeypatch):
    connect.cache_dir().mkdir(parents=True)
    monkeypatch.setattr(connect, "_remove_tree", lambda folder: [str(folder / "onnxruntime.dll")])
    assert any("are still in use. Close your AI tools, then delete that folder" in line for line in connect.uninstall(delete_data=False))


def test_cli_connect_needs_a_lasting_command(home, capsys):
    (home / ".claude").mkdir()
    assert cli.main(["connect", "--yes"]) == 2
    assert "uv tool install titrate-second-brain" in capsys.readouterr().err


def a_command(folder):
    folder.mkdir(parents=True)
    path = folder / ("second-brain.exe" if os.name == "nt" else "second-brain")
    path.write_text("", encoding="utf-8")
    path.chmod(0o755)
    return path


def test_an_installed_command_is_found_behind_a_temporary_one(home, monkeypatch):
    npx = a_command(home / ".npm" / "_npx" / "1a2b" / "node_modules" / ".bin").parent
    uvx = a_command(home / "cache" / "archive-v0" / "xyz" / "bin").parent
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, (npx, uvx))))
    assert connect.find_executable()[0] is None and "temporary" in connect.find_executable()[1]
    real = a_command(home / "bin")
    monkeypatch.setenv("PATH", os.pathsep.join(map(str, (npx, uvx, real.parent))))
    assert connect.Path(connect.find_executable()[0]) == real


def test_a_command_uv_installed_is_found_before_its_folder_is_on_the_path(home, monkeypatch):
    real, which = a_command(home / "uv" / "bin"), connect.which
    monkeypatch.setattr(connect, "which", lambda name, path=None: "/fake/uv" if name == "uv" else which(name, path=path))
    monkeypatch.setattr(connect.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, f"{real.parent}\n", ""))
    assert connect.Path(connect.find_executable()[0]) == real


def test_the_plugin_already_connects_claude_code(home):
    (home / ".cursor").mkdir()
    (home / ".claude").mkdir()
    settings = home / ".claude" / "settings.json"
    settings.write_text(json.dumps({"enabledPlugins": {"second-brain@titrate-second-brain": True}}), encoding="utf-8")
    assert connect.plugin_enabled(home) and connect.connections(home)["Claude Code plugin"]
    assert [c["tool"] for c in connect.connect(home, EXE, hook=True, mcp=True)] == ["Cursor"]
    settings.write_text(json.dumps({"enabledPlugins": {"second-brain@titrate-second-brain": False}}), encoding="utf-8")
    connect.connect(home, EXE, hook=True, mcp=False)
    assert "keep one" not in doctor.render(doctor.report(home=home))
    settings.write_text(json.dumps({**read(settings), "enabledPlugins": {"second-brain@titrate-second-brain": True}}), encoding="utf-8")
    assert "keep one" in doctor.render(doctor.report(home=home))


def test_cli_connect_dry_run_changes_nothing(home, capsys):
    (home / ".claude").mkdir()
    assert cli.main(["connect", "--exe", EXE, "--dry-run"]) == 0
    assert "point it to a note when one fits" in capsys.readouterr().out
    assert not (home / ".claude" / "settings.json").exists()


def test_cli_uninstall_without_a_terminal_must_say_what_to_keep(home, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli.main(["uninstall"]) == 2
    assert "--keep-data or --delete-data" in capsys.readouterr().err


def test_removing_our_hook_keeps_another_tools_hook_in_the_same_group(home):
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir()
    other = {"type": "command", "command": "other-tool"}
    ours = {"type": "command", "command": EXE, "args": connect.HOOK_ARGS}
    settings.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [other, ours]}]}}), encoding="utf-8")
    assert connect.remove_claude_hook(settings) == "removed"
    assert read(settings) == {"hooks": {"UserPromptSubmit": [{"hooks": [other]}]}}


def test_a_failed_removal_stays_recorded_for_the_next_uninstall(home):
    config.save_settings({"memory": {"fade_days": 90}})
    (home / ".cursor").mkdir()
    connect.connect(home, EXE, hook=False, mcp=True)
    cursor = home / ".cursor" / "mcp.json"
    cursor.write_text("// now has a comment" + chr(10) + cursor.read_text(encoding="utf-8"), encoding="utf-8")
    report = connect.uninstall(delete_data=True)
    assert any("run uninstall again" in line for line in report)
    assert [c["tool"] for c in config.load_manifest()["changes"]] == ["Cursor"]
    assert config.settings_path().exists()                       # nothing deleted while entries remain


def test_unexpected_shapes_are_skipped_and_other_tools_still_connect(home):
    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), "utf-8")

    write(home / ".claude" / "settings.json", {"hooks": ["not", "a", "dict"]})
    write(home / ".cursor" / "mcp.json", {"mcpServers": ["not a dict"]})
    (home / ".gemini").mkdir()
    changes = {c["tool"]: c for c in connect.connect(home, EXE, hook=True, mcp=True)}
    assert changes["Claude Code"]["status"] == "skipped"
    assert changes["Cursor"]["status"] == "skipped" and "paste" in changes["Cursor"]
    assert changes["Gemini CLI"]["status"] == "added"
    assert [c["tool"] for c in config.load_manifest()["changes"]] == ["Gemini CLI"]


def test_backups_of_files_with_the_same_name_do_not_overwrite_each_other(home):
    for folder in (".claude", ".gemini"):
        (home / folder).mkdir()
        (home / folder / "settings.json").write_text(json.dumps({"from": folder}), encoding="utf-8")
    changes = connect.connect(home, EXE, hook=True, mcp=True)
    backups = [c["backup"] for c in changes if c.get("backup")]
    assert len(backups) == len(set(backups)) == 2
    assert sorted(read(connect.Path(b))["from"] for b in backups) == [".claude", ".gemini"]


def test_a_users_own_entry_is_left_alone(home):
    path = home / ".cursor" / "mcp.json"
    path.parent.mkdir()
    mine = {"mcpServers": {"second-brain": {"command": "my-own-brain"}}}
    path.write_text(json.dumps(mine), encoding="utf-8")
    [change] = [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "Cursor"]
    assert change["status"] == "skipped" and read(path) == mine
    assert connect.remove_json_mcp(path, ["mcpServers"], {"command": EXE, "args": ["mcp"]}) == "nothing to remove"
    assert read(path) == mine


def test_writes_go_through_a_symlinked_settings_file(home, tmp_path):
    real = tmp_path / "dotfiles" / "settings.json"
    real.parent.mkdir()
    real.write_text("{}", encoding="utf-8")
    link = home / ".claude" / "settings.json"
    link.parent.mkdir()
    try:
        link.symlink_to(real)
    except OSError:
        pytest.skip("symlinks not available here")
    connect.add_claude_hook(home, EXE)
    assert link.is_symlink() and len(our_hooks(read(real))) == 1


def test_an_entry_from_an_older_path_is_repaired(home):
    path = home / ".cursor" / "mcp.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"mcpServers": {"second-brain": {"command": "/old/bin/second-brain", "args": ["mcp"]}}}), "utf-8")
    [change] = [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "Cursor"]
    assert change["status"] == "added"
    assert read(path) == {"mcpServers": {"second-brain": {"command": EXE, "args": ["mcp"]}}}


def test_a_hook_from_an_older_path_is_repaired(home):
    (home / ".claude").mkdir()
    connect.connect(home, "/old/bin/second-brain", hook=True, mcp=False)
    [change] = connect.connect(home, EXE, hook=True, mcp=False)
    [hook] = our_hooks(read(home / ".claude" / "settings.json"))
    assert change["status"] == "added" and hook["command"] == EXE
    assert connect.uninstall(delete_data=False)[0] == "Claude Code (recall hook): removed"


@pytest.mark.parametrize("before, status, calls", [
    (None, "added", ["add"]),
    ({"type": "stdio", "command": EXE, "args": ["mcp"], "env": {}}, "already there", []),
    ({"type": "stdio", "command": "/old/bin/second-brain", "args": ["mcp"]}, "added", ["remove", "add"]),
    ({"command": "theirs", "args": []}, "skipped", []),
])
@pytest.mark.parametrize("own_folder", [False, True])
def test_claude_mcp_entry_is_added_repaired_or_left(home, monkeypatch, before, status, calls, own_folder):
    if own_folder:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / "elsewhere"))
    connect.claude_dir(home).mkdir()
    if before:
        connect.claude_state(home).write_text(json.dumps({"mcpServers": {"second-brain": before}}), encoding="utf-8")
    ran = []
    monkeypatch.setattr(connect, "which", lambda name: "/fake/claude" if name == "claude" else None)
    monkeypatch.setattr(connect.subprocess, "run",
                        lambda cmd, **kw: ran.append(cmd[2]) or subprocess.CompletedProcess(cmd, 0, "", ""))
    [change] = connect.connect(home, EXE, hook=False, mcp=True)
    assert (change["status"], ran) == (status, calls)
    assert connect.connections(home)["Claude Code MCP"] == bool(before)


def test_connect_stops_at_broken_settings_before_it_changes_anything(home, capsys):
    (home / ".cursor").mkdir()
    config.settings_path().parent.mkdir(parents=True)
    config.settings_path().write_text("broken = [", encoding="utf-8")
    assert cli.main(["connect", "--yes", "--exe", EXE]) == 2
    assert "could not be read" in capsys.readouterr().err and not list((home / ".cursor").iterdir())


THEIRS = {"type": "http", "url": "https://example.com/mcp"}


@pytest.mark.parametrize("entry", [None, THEIRS])
def test_a_claude_entry_removed_or_replaced_by_hand_does_not_hold_up_uninstall(home, entry):
    state = connect.claude_state(home)
    text = json.dumps({"mcpServers": {"second-brain": entry} if entry else {}})
    state.write_text(text, encoding="utf-8")
    config.save_manifest({"changes": [{"tool": "Claude Code", "kind": "mcp-cli", "file": str(state)}]})
    report = connect.uninstall(delete_data=True)
    assert "Claude Code (MCP server): nothing to remove" in report
    assert not config.config_dir().exists() and state.read_text(encoding="utf-8") == text


def test_our_claude_entry_stays_on_record_while_the_claude_command_is_missing(home, monkeypatch, capsys):
    state = home / "elsewhere" / ".claude.json"
    state.parent.mkdir()
    state.write_text(json.dumps({"mcpServers": {"second-brain": {"command": EXE, "args": ["mcp"]}}}), encoding="utf-8")
    config.save_manifest({"changes": [{"tool": "Claude Code", "kind": "mcp-cli", "file": str(state)}]})
    assert cli.main(["uninstall", "--keep-data"]) == 1
    assert "the claude command is not on PATH" in capsys.readouterr().out and config.load_manifest()["changes"]
    ran = []
    monkeypatch.setattr(connect, "which", lambda name: "/fake/claude")
    monkeypatch.setattr(connect.subprocess, "run", lambda cmd, env, **kw: ran.append(env["CLAUDE_CONFIG_DIR"])
                        or subprocess.CompletedProcess(cmd, 0, "", ""))
    assert cli.main(["uninstall", "--keep-data"]) == 0
    assert ran == [str(state.parent)]   # the file it was added to, though CLAUDE_CONFIG_DIR is not set now


def test_a_record_that_cannot_be_saved_stops_nothing_and_is_made_up_for(home, monkeypatch):
    for folder in (".cursor", ".gemini"):
        (home / folder).mkdir()
    save = config.save_manifest

    def broken(_):
        raise PermissionError(13, "read only")

    monkeypatch.setattr(config, "save_manifest", broken)
    changes = connect.connect(home, EXE, hook=False, mcp=True)
    assert [c["status"] for c in changes] == ["added"] * 2 and "uninstall will not know" in changes[0]["reason"]
    monkeypatch.setattr(config, "save_manifest", save)
    assert [c["status"] for c in connect.connect(home, EXE, hook=False, mcp=True)] == ["already there"] * 2
    connect.uninstall(delete_data=False)
    assert read(home / ".cursor" / "mcp.json") == {} == read(home / ".gemini" / "settings.json")


def test_connect_takes_only_a_command_that_uninstall_can_find_again(home, tmp_path, monkeypatch, capsys):
    (home / ".cursor").mkdir()
    assert cli.main(["connect", "--yes", "--exe", str(tmp_path / "sb-wrapper.cmd")]) == 2
    assert "must be a command called second-brain" in capsys.readouterr().err
    monkeypatch.chdir(tmp_path)
    assert cli.main(["connect", "--yes", "--exe", "./second-brain"]) == 0
    assert read(home / ".cursor" / "mcp.json")["mcpServers"]["second-brain"]["command"] == str(tmp_path / "second-brain")


def test_a_settings_file_with_a_byte_order_mark_is_read(home):
    path = home / ".cursor" / "mcp.json"
    path.parent.mkdir()
    path.write_text('{"mcpServers": {"other": {"command": "x"}}}', encoding="utf-8-sig")
    [change] = connect.connect(home, EXE, hook=False, mcp=True)
    assert change["status"] == "added" and set(read(path)["mcpServers"]) == {"other", "second-brain"}


def test_skipped_deletion_is_reported_plainly(home):
    path = home / ".cursor" / "mcp.json"
    (home / ".cursor").mkdir()
    connect.connect(home, EXE, hook=False, mcp=True)
    path.write_text("not json", encoding="utf-8")
    report = connect.uninstall(delete_data=True)
    assert any(line.startswith("Did not delete your settings yet") for line in report)


def test_paste_snippet_has_the_full_nesting(home):
    folder = home / ".config" / "opencode"
    folder.mkdir(parents=True)
    (folder / "opencode.jsonc").write_text("{}", encoding="utf-8")
    [change] = [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "OpenCode"]
    assert json.loads(change["paste"]) == {"mcp": {"servers": {"second-brain": {"type": "local", "command": [EXE, "mcp"]}}}}


def test_codex_is_connected_through_its_own_cli_only_when_installed(home, codex):
    assert not [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "Codex"]
    (home / ".codex").mkdir()
    assert any(step.startswith("Codex: let it save and search notes") for step in connect.plan(home, hook=False, mcp=True))
    [change] = [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "Codex"]
    assert change["status"] == "added" and change["kind"] == "mcp-cli"
    assert codex["calls"] == [[CODEX, "mcp", "add", "second-brain", "--", EXE, "mcp"]]
    second = [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "Codex"]
    assert second[0]["status"] == "already there" and len(codex["calls"]) == 1


def test_codex_is_skipped_without_its_command(home):
    (home / ".codex").mkdir()
    [change] = connect.connect(home, EXE, hook=False, mcp=True)
    assert change["status"] == "skipped" and "the codex command is not on PATH" in change["reason"]
    assert not config.load_manifest()["changes"]
    assert not (home / ".codex" / "config.toml").exists()


def test_uninstall_removes_the_codex_entry(home, codex):
    (home / ".codex").mkdir()
    connect.connect(home, EXE, hook=False, mcp=True)
    report = connect.uninstall(delete_data=True)
    assert codex["calls"][-1] == [CODEX, "mcp", "remove", "second-brain"]
    assert "Codex (MCP server): removed" in report
    assert not config.config_dir().exists()


def test_a_failed_codex_removal_stays_recorded_for_the_next_uninstall(home, codex):
    (home / ".codex").mkdir()
    connect.connect(home, EXE, hook=False, mcp=True)
    codex["fail"] = True
    report = connect.uninstall(delete_data=True)
    assert "Codex (MCP server): could not write config.toml" in report
    assert [c["tool"] for c in config.load_manifest()["changes"]] == ["Codex"]
    codex["fail"] = False
    assert "Codex (MCP server): removed" in connect.uninstall(delete_data=True)


def test_uninstall_without_the_codex_command_keeps_the_record_until_it_can_remove_the_entry(home, codex, monkeypatch):
    (home / ".codex").mkdir()
    connect.connect(home, EXE, hook=False, mcp=True)
    which = connect.which
    monkeypatch.setattr(connect, "which", lambda name: None if name == "codex" else which(name))
    connect.uninstall(delete_data=True)
    assert [c["tool"] for c in config.load_manifest()["changes"]] == ["Codex"]
    monkeypatch.setattr(connect, "which", which)
    assert "Codex (MCP server): removed" in connect.uninstall(delete_data=True)


def test_a_users_own_codex_entry_is_left_alone(home, codex):
    path = home / ".codex" / "config.toml"
    path.parent.mkdir()
    mine = '[mcp_servers.second-brain]\ncommand = "my-own-brain"\n'
    path.write_text(mine, encoding="utf-8")
    [change] = [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "Codex"]
    assert change["status"] == "skipped" and "different entry" in change["reason"]
    assert connect.codex_mcp("remove", path)["status"] == "nothing to remove"
    assert codex["calls"] == [] and path.read_text(encoding="utf-8") == mine


def test_codex_follows_codex_home(home, codex, tmp_path, monkeypatch):
    custom = tmp_path / "codex-home"
    custom.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(custom))
    [change] = [c for c in connect.connect(home, EXE, hook=False, mcp=True) if c["tool"] == "Codex"]
    assert change["status"] == "added" and change["file"] == str(custom / "config.toml")
    assert "[mcp_servers.second-brain]" in (custom / "config.toml").read_text(encoding="utf-8")
    assert not (home / ".codex").exists()


def test_an_unknown_record_from_a_newer_version_stays(home):
    future = {"tool": "Claude Code", "kind": "statusline", "file": "x"}
    config.save_manifest({"changes": [future]})
    assert any("cannot remove a statusline" in line for line in connect.uninstall(delete_data=True))
    assert config.load_manifest()["changes"] == [future]


def test_cli_connect_and_uninstall_round_trip(home, capsys):
    (home / ".claude").mkdir()
    (home / ".cursor").mkdir()
    assert cli.main(["connect", "--exe", EXE, "--yes"]) == 0
    out = capsys.readouterr().out
    assert "Claude Code: connected" in out and "Cursor: connected" in out
    assert cli.main(["doctor"]) == 0
    assert "Connected: Claude Code hook, Cursor MCP" in capsys.readouterr().out
    assert cli.main(["uninstall", "--keep-data"]) == 0
    assert our_hooks(read(home / ".claude" / "settings.json")) == []
    assert "none yet (run: second-brain setup)" in (cli.main(["doctor"]), capsys.readouterr().out)[1]


def test_connect_without_a_yes_changes_nothing(home, monkeypatch, capsys):
    (home / ".claude").mkdir()
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli.main(["connect", "--exe", EXE]) == 1
    assert "add --yes" in capsys.readouterr().out and not (home / ".claude" / "settings.json").exists()


# Beside Titrate, which uses the same engine

def titrate_notes(table="enabled = true\n", folder=None):
    base = config.config_dir().parent / "titrate"
    base.mkdir(parents=True)
    (base / "titrate.toml").write_text(f"# mine\npacks = ['teacher']\n\n[memory]\n{table}", encoding="utf-8")
    a_note(folder or base / "memory")
    return base


def test_titrate_never_takes_our_entries_for_its_own(home):
    # Titrate 0.8.0 owns any entry whose command starts with "titrate" and removes it when it is uninstalled
    (home / ".claude").mkdir()
    connect.connect(home, connect.NAME, hook=True, mcp=True)
    assert not connect.NAME.startswith("titrate")
    [hook] = our_hooks(read(home / ".claude" / "settings.json"))
    assert not connect.Path(hook["command"]).stem.startswith("titrate")


def test_a_titrate_hook_is_not_ours(home):
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir()
    theirs = {"hooks": {"UserPromptSubmit": [{"hooks": [
        {"type": "command", "command": "/opt/bin/titrate", "args": ["hook", "claude-code"]}]}]}}
    settings.write_text(json.dumps(theirs), encoding="utf-8")
    assert connect.connections(home)["Claude Code hook"] is False
    assert connect.add_claude_hook(home, EXE)["status"] == "added"
    assert connect.remove_claude_hook(settings) == "removed" and read(settings) == theirs


def test_titrate_notes_are_used_where_they_are(home, tmp_path):
    from second_brain.settings import load

    elsewhere = tmp_path / "my notes"
    base = titrate_notes(f"enabled = true\ndata_dir = '{elsewhere}'\n[memory.projects.app]\nmatch = ['github.com/o/app']\n",
                         elsewhere)
    found = connect.notes_to_reuse()
    assert (found["notes"], found["folder"], found["on"]) == (1, elsewhere.resolve(), True)
    connect.use_titrate_notes(found)
    cfg = load()
    assert cfg.data_dir == elsewhere.resolve() and cfg.enabled and list(cfg.projects) == ["app"]
    assert connect.notes_to_reuse() is None   # settled, so it is not asked again
    before = (base / "titrate.toml").read_text(encoding="utf-8")
    connect.turn_titrate_off(found)
    assert (base / "titrate.toml").read_text(encoding="utf-8") == before.replace("enabled = true", "enabled = false")
    report = connect.uninstall(delete_data=True, delete_notes=True)
    assert any("it is outside the second brain's own folder" in line for line in report)
    assert list((elsewhere / "notes").rglob("*.md"))


def test_titrate_notes_in_its_own_folder_are_found_and_never_deleted(home):
    base = titrate_notes("enabled = false\n")
    found = connect.notes_to_reuse()
    assert found["folder"] == (base / "memory").resolve() and found["on"] is False
    connect.use_titrate_notes(found)
    connect.uninstall(delete_data=True, delete_notes=True)
    assert list((base / "memory" / "notes").rglob("*.md"))


@pytest.mark.parametrize("text", ["memory = 3\n", "[memory\n", "[memory]\ndata_dir = 5\n", ""])
def test_odd_titrate_settings_offer_nothing_odd(home, text):
    base = titrate_notes()
    (base / "titrate.toml").write_text(text, encoding="utf-8")
    found = connect.notes_to_reuse()
    assert found is None or found["folder"] == (base / "memory").resolve()


def test_notes_of_our_own_are_never_swapped_for_titrates(home):
    titrate_notes()
    a_note(config.config_dir() / "memory")
    assert connect.notes_to_reuse() is None


def test_doctor_warns_when_both_are_on(home, capsys):
    titrate_notes()
    assert cli.main(["doctor"]) == 0
    assert "titrate memory off" in capsys.readouterr().out


def test_connect_mentions_titrates_notes(home, capsys):
    titrate_notes()
    (home / ".cursor").mkdir()
    assert cli.main(["connect", "--exe", EXE, "--yes"]) == 0
    assert "Titrate already keeps 1 note in" in capsys.readouterr().out
