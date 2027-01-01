"""The notes window: who may talk to its server, and what the owner of the notes can do in it."""

import contextlib
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time

import pytest

from second_brain import cli, trash
from second_brain.api import Memory
from second_brain.settings import load
from second_brain.ui import server, window
from second_brain.ui.api import LONG, PAGE_SIZE, NotesApi, page, project_name, state

HERE = server.STATIC.parent
SHOP = "github.com/someone/shop"


@pytest.fixture
def api():
    a = NotesApi(load())
    yield a
    a.memory.close()


@pytest.fixture
def live(api):
    s = server.Server(page(), api, 0)
    thread = threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    yield s
    s.shutdown()
    s.server_close()
    thread.join(5)


def write(ns, title, body="Some text."):
    with contextlib.closing(Memory(load())) as m:
        return m.store.write(ns, title, body, {})["id"]


def ask(s, path, body=None, method=None, **headers):
    """(status, answer, headers) as the page itself would ask, apart from the headers given; None leaves one out."""
    sent = {"Host": f"127.0.0.1:{s.server_port}", "X-Page-Token": s.token, "Content-Type": "application/json",
            **{k.replace("_", "-"): v for k, v in headers.items()}}
    data = None if body is None else body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()   # as a browser sends it
    c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=30)
    try:
        c.putrequest(method or ("GET" if body is None else "POST"), path, skip_host=True, skip_accept_encoding=True)
        for k, v in {**sent, **({} if data is None else {"Content-Length": str(len(data))})}.items():
            if v is not None:
                c.putheader(k, v)
        c.endheaders(data)
        answer = c.getresponse()
        raw = answer.read()
        return answer.status, json.loads(raw) if answer.headers.get_content_type() == "application/json" else raw, answer.headers
    finally:
        c.close()


# who may ask

def test_the_page_and_its_files_are_served_with_strict_headers(live):
    status, body, headers = ask(live, "/", X_Page_Token=None)
    assert status == 200 and b'<div id="app">' in body
    policy = headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy and "unsafe" not in policy and "http" not in policy
    assert headers["X-Frame-Options"] == "DENY" and headers["Cache-Control"] == "no-store"
    for name in re.findall(rb'(?:href|src)="(/[^"]+)"', body):
        assert ask(live, name.decode())[0] == 200


def test_every_file_a_script_asks_for_is_there_and_no_other_site_is_asked(live):
    for path in (*server.STATIC.iterdir(), *(HERE / "window").iterdir()):
        if path.suffix not in (".js", ".css", ".html") or path.name == "preact-htm.js":
            continue
        content = path.read_text(encoding="utf-8")
        assert not re.search(r"""(?:src|href|url|from|fetch|import)\s*[=(]?\s*["'`]?(?:https?:)?//(?!/)\w""", content), path.name
        assert "innerHTML" not in content and "dangerouslySet" not in content
        for name in re.findall(r"""(?:from\s+"|url\(["']?)(/[\w.-]+)""", content):
            assert name in live.files, f"{path.name} needs {name}"


@pytest.mark.parametrize("headers", [
    {"X_Page_Token": None}, {"X_Page_Token": "wrong"}, {"Host": "evil.example"}, {"Host": "evil.example:8769"},
    {"Origin": "http://evil.example"}, {"Origin": "null"}, {"Sec_Fetch_Site": "cross-site"}])
def test_nobody_else_can_read_or_change_the_notes(live, headers):
    note = write("global", "Coffee")
    assert ask(live, "/api/notes", **headers)[0] in (401, 403)
    assert ask(live, "/api/note/forget", {"id": note}, **headers)[0] in (401, 403)
    assert ask(live, f"/api/note?id={note}")[0] == 200


def test_the_address_works_once_and_does_not_hold_the_key(live):
    address = live.address()
    assert live.token not in address
    code = address.partition("#enter=")[2]
    assert ask(live, "/page/enter", {"code": code}, X_Page_Token=None)[1] == {"token": live.token}
    assert ask(live, "/page/enter", {"code": code}, X_Page_Token=None)[0] == 403


@pytest.mark.parametrize("body, status", [(b"[]", 400), (b"{", 400), (b"x" * (server.MAX_BODY + 1), 413), (b"x" * (5 * server.MAX_BODY), 413)])
def test_what_is_not_a_request_is_refused(live, body, status):
    assert ask(live, "/api/note/add", body)[0] == status


def test_a_long_note_fits_into_one_request_in_any_script(live):
    assert ask(live, "/api/note/add", {"title": "Long", "body": "\u6f22" * LONG, "project": "global"})[0] == 200
    status, answer, _ = ask(live, "/api/note/add", {"title": "Longer", "body": "\u6f22" * (LONG + 1), "project": "global"})
    assert status == 400 and "characters" in answer["error"]


# what the window does

def test_the_list_shows_every_project_newest_first_and_finds_words(live):
    write("global", "Coffee", "Black, no sugar.")
    write(SHOP, "Retry policy", "Three tries, then the queue.")
    seen = ask(live, "/api/notes")[1]
    assert [(p["id"], p["name"], p["notes"]) for p in seen["projects"]] == [("global", "Every project", 1), (SHOP, "shop", 1)]
    assert {n["title"] for n in seen["items"]} == {"Coffee", "Retry policy"} and not seen["more"]
    assert [n["title"] for n in ask(live, f"/api/notes?project={SHOP}")[1]["items"]] == ["Retry policy"]
    assert [n["title"] for n in ask(live, "/api/notes?q=queue")[1]["items"]] == ["Retry policy"]
    gone = ask(live, "/api/notes?project=not-there")[1]
    assert gone["project"] == "" and len(gone["items"]) == 2


def test_a_long_list_comes_in_parts(api):
    with contextlib.closing(Memory(load())) as m:
        for n in range(PAGE_SIZE + 2):
            m.store.write("global", f"Note number {n}", f"Text {n}", {})
    first = api.notes({})
    rest = api.notes({"from": str(PAGE_SIZE)})
    assert len(first["items"]) == PAGE_SIZE and first["more"] and len(rest["items"]) == 2 and not rest["more"]
    assert len({n["id"] for n in first["items"] + rest["items"]}) == PAGE_SIZE + 2


def test_a_note_is_added_changed_brought_back_forgotten_and_put_back(live):
    status, made, _ = ask(live, "/api/note/add", {"title": "Tabs", "body": "Two spaces.", "project": "global"})
    assert status == 200
    note = ask(live, f"/api/note?id={made['id']}")[1]
    assert note["title"] == "Tabs" and note["body"].strip() == "Two spaces." and not note["fixed"] and note["versions"] == []

    status, saved, _ = ask(live, "/api/note/edit", {"id": note["id"], "seen": note["seen"], "title": "Tabs", "body": "Four spaces."})
    assert status == 200
    changed = ask(live, f"/api/note?id={note['id']}")[1]
    assert changed["body"].strip() == "Four spaces." and len(changed["versions"]) == 1
    assert ask(live, "/api/notes?q=four")[1]["items"][0]["id"] == note["id"]
    old = ask(live, f"/api/note?id={note['id']}&version={changed['versions'][0]}")[1]
    assert old["body"].strip() == "Two spaces."

    assert ask(live, "/api/note/restore", {"id": note["id"], "seen": saved["seen"], "version": changed["versions"][0]})[0] == 200
    assert ask(live, f"/api/note?id={note['id']}")[1]["body"].strip() == "Two spaces."

    assert ask(live, "/api/note/forget", {"id": note["id"]})[0] == 200
    assert ask(live, f"/api/note?id={note['id']}")[0] == 404
    [gone] = ask(live, "/api/forgotten")[1]["notes"]
    assert gone["title"] == "Tabs"
    assert ask(live, "/api/notes")[1]["forgotten"] == 1
    assert ask(live, "/api/note/put_back", {"entry": gone["entry"]})[0] == 200
    assert ask(live, f"/api/note?id={note['id']}")[1]["title"] == "Tabs"


def test_a_note_that_changed_meanwhile_is_not_overwritten(live):
    name = write("global", "Tabs", "Two spaces.")
    note = ask(live, f"/api/note?id={name}")[1]
    first = {"id": name, "seen": note["seen"], "title": "Tabs", "body": "Four spaces."}
    assert ask(live, "/api/note/edit", first)[0] == 200
    status, answer, _ = ask(live, "/api/note/edit", {**first, "body": "Eight spaces."})
    assert status == 409 and "changed" in answer["error"].lower()
    assert ask(live, f"/api/note?id={name}")[1]["body"].strip() == "Four spaces."


def test_the_forgotten_note_that_was_chosen_comes_back(live):
    for body in ("The older one.", "The newer one."):
        name = write("global", "Plan", body)
        assert ask(live, "/api/note/forget", {"id": name})[0] == 200
    older = ask(live, "/api/forgotten")[1]["notes"][1]
    assert ask(live, "/api/note/put_back", {})[0] == 404
    assert ask(live, "/api/note/put_back", {"entry": "../" + older["entry"]})[0] == 404
    assert ask(live, "/api/note/put_back", {"entry": older["entry"]})[0] == 200
    assert ask(live, f"/api/note?id={name}")[1]["body"] == "The older one."


def test_forgetting_takes_an_id_and_never_a_title(live):
    write("global", "Coffee")
    assert ask(live, "/api/note/forget", {"id": "Coffee"})[0] == 404
    assert not trash.entries(load())


@pytest.mark.parametrize("data", [{"title": "", "body": "x"}, {"title": "x", "body": "  "}, {"title": 3, "body": "x"},
                                  {"title": "x", "body": "x", "project": "github.com/new/place"},
                                  {"title": "x", "body": "x", "project": "team:somewhere"}])
def test_a_note_that_cannot_be_saved_is_refused_in_words(live, data):
    status, answer, _ = ask(live, "/api/note/add", data)
    assert status == 400 and answer["error"]
    assert ask(live, "/api/notes")[1]["items"] == []


@pytest.mark.parametrize("name", ["../../settings", "global/../../x.md", "C:/Windows/win.ini", "", "global/none.md"])
def test_only_notes_can_be_opened(live, name):
    assert ask(live, "/api/note?id=" + name)[0] in (400, 404)


@pytest.mark.parametrize("ns, name", [("global", "Every project"), (SHOP, "shop"), ("path:C:\\work\\my app", "my app"),
                                      ("path:/home/me/shop/", "shop"), ("team:/srv/notes", "notes (shared)")])
def test_projects_have_names_people_know(ns, name):
    assert project_name(ns) == name


LINUX = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0100007F:223F 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 1 1
   1: {row} 00000000:00000000 00:00000000 00000000  {uid}        0 2 1
"""


@pytest.mark.parametrize("row, uid, wsl, allowed", [
    ("0100007F:C350 0100007F:223F 01", 1000, False, True), ("0100007F:C350 0100007F:223F 01", 1001, False, False),
    ("0100007F:C350 0100007F:223F 01", 0, False, True), ("0100007F:223F 0100007F:C350 01", 1000, False, False),
    ("0100007F:C351 0100007F:223F 01", 1000, False, False), ("0100007F:C350 0100007F:223F 06", 0, False, False),
    ("0000000000000000FFFF00000100007F:C350 0000000000000000FFFF00000100007F:223F 01", 1000, False, True),
    ("0100007F:C351 0100007F:223F 01", 1001, True, True), ("0100007F:C350 0100007F:223F 01", 1001, True, False)])
def test_on_linux_the_code_works_for_its_own_user_only(monkeypatch, tmp_path, row, uid, wsl, allowed):
    if sys.byteorder != "little":
        pytest.skip("the sample is from a little-endian machine")
    listed = tmp_path / "tcp"
    listed.write_text(LINUX.format(row=row, uid=uid), encoding="utf-8")
    monkeypatch.setattr(server, "Path", lambda *parts: listed if parts == ("/proc/net", "tcp") else tmp_path / "none")
    monkeypatch.setattr(server.os, "name", "posix")
    monkeypatch.setattr(server.os, "getuid", lambda: 1000, raising=False)
    monkeypatch.setattr(server.sys, "platform", "linux")
    monkeypatch.setattr(server, "in_wsl", lambda: wsl)
    result = server.same_user("127.0.0.1", 50000, 8767)
    monkeypatch.undo()
    assert result is allowed


@pytest.mark.parametrize("line, allowed", [("n127.0.0.1:50000->127.0.0.1:8767", True), ("n127.0.0.1:8767->127.0.0.1:50000", False), ("", False)])
def test_on_macos_the_code_works_for_its_own_user_only(monkeypatch, line, allowed):
    monkeypatch.setattr(server.os, "name", "posix")
    monkeypatch.setattr(server.os, "getuid", lambda: 501, raising=False)
    monkeypatch.setattr(server.sys, "platform", "darwin")
    monkeypatch.setattr(server.shutil, "which", lambda *_, **__: "/usr/sbin/lsof")
    monkeypatch.setattr(server.subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 0, f"p1\nf3\n{line}\n", ""))
    result = server.same_user("127.0.0.1", 50000, 8767)
    monkeypatch.undo()
    assert result is allowed


def test_another_users_try_does_not_use_up_the_code(live, monkeypatch):
    code = live.new_code()
    with monkeypatch.context() as m:
        m.setattr(server, "same_user", lambda *_: False)
        assert ask(live, "/page/enter", {"code": code}, X_Page_Token=None)[0] == 403
    assert ask(live, "/page/enter", {"code": code}, X_Page_Token=None)[1] == {"token": live.token}


def test_a_computer_that_slept_does_not_stop_the_window(api, monkeypatch):
    now, stopped = [1000.0], []
    s = server.Server(page(), api, 0)
    try:
        s.last = now[0]
        monkeypatch.setattr(server.time, "monotonic", lambda: now[0])
        naps = iter([8 * 3600])
        monkeypatch.setattr(server.time, "sleep", lambda seconds: now.__setitem__(0, now[0] + next(naps, seconds)))
        monkeypatch.setattr(s, "shutdown", lambda: stopped.append(now[0]))
        s.stop_when_idle()
        assert stopped[0] >= 1000 + 8 * 3600 + server.IDLE
    finally:
        s.server_close()


def test_it_stops_when_nobody_asks_any_more(api):
    s = server.Server(page(), api, 0)
    thread = threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    s.stop_when_idle(0.1)
    thread.join(5)
    assert not thread.is_alive()
    s.server_close()


def test_many_requests_at_once_are_all_answered(live):
    results = []
    threads = [threading.Thread(target=lambda: results.append(ask(live, "/logo.svg")[0])) for _ in range(40)]
    [t.start() for t in threads], [t.join(20) for t in threads]
    assert results == [200] * 40


# the command

def test_open_prints_an_address_that_works_and_a_second_one_joins_it(monkeypatch, capsys):
    started, start = [], server.start
    monkeypatch.setattr(server, "start", lambda *a: started.append(start(*a)) or started[0])
    record, results = server._record(page()), []
    thread = threading.Thread(target=lambda: results.append(cli.main(["open", "--no-open"])), daemon=True)
    thread.start()
    until = time.monotonic() + 30
    while server.running(page()) is None and time.monotonic() < until:
        time.sleep(0.05)
    try:
        if os.name != "nt":
            assert record.stat().st_mode & 0o077 == 0
        assert cli.main(["open", "--no-open"]) == 0
    finally:
        started[0].shutdown()
        thread.join(30)
    assert results == [0] and not record.exists() and server.running(page()) is None
    out = capsys.readouterr().out
    assert "open already" in out
    codes = re.findall(r"http://127\.0\.0\.1:\d+/#enter=(\S+)", out)
    assert len(set(codes)) == 2 and all(started[0].use_code(c) for c in codes)


@pytest.fixture
def recorded(live):
    file = server._record(page())
    file.parent.mkdir(parents=True, exist_ok=True)

    def write_record(**other):
        file.write_text(json.dumps({"port": live.server_port, "token": live.token, "state": live.api.state, **other}), encoding="utf-8")
    write_record()
    return write_record


def test_only_a_server_that_knows_the_token_is_taken_for_this_one(live, recorded, monkeypatch):
    assert server.running(page())
    asked = []
    monkeypatch.setattr(server.Handler, "do_POST", lambda self: asked.append(dict(self.headers)) or self._json(200, {"proof": "x", "code": "x"}))
    assert server.running(page()) is None
    assert len(asked) == 1 and live.token not in str(asked)


def test_a_window_with_other_settings_or_another_version_makes_way(live, recorded):
    assert server.running(page(), live.api.state)
    before = state(load())
    assert cli.main(["recall", "off"]) == 0
    assert state(load()) != before
    assert server.running(page(), state(load())) is None
    assert live._BaseServer__is_shut_down.wait(5)


def test_the_page_opens_while_the_server_already_answers(live, api, monkeypatch):
    answered = threading.Event()
    s = server.Server(page(), api, 0)

    def browser_in_the_terminal():   # it only returns when its user closes it
        assert ask(s, "/")[0] == 200
        answered.set()
        s.shutdown()

    thread = threading.Thread(target=server.serve, args=(s, browser_in_the_terminal), daemon=True)
    thread.start()
    assert answered.wait(10)
    thread.join(10)
    assert not thread.is_alive()


def test_an_app_window_when_there_is_a_browser_for_it(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")   # elsewhere than on Linux it does not matter
    started, opened = [], []
    monkeypatch.setattr(window.subprocess, "Popen", lambda command, **k: started.append(command))
    monkeypatch.setattr(window.webbrowser, "open", lambda address: opened.append(address) or True)
    monkeypatch.setattr(window, "in_wsl", lambda: False)
    monkeypatch.setattr(window, "app_browser", lambda: "chrome")
    assert window.show("http://x/") and started == [["chrome", "--app=http://x/"]]
    assert window.show("http://y/", app=False) and opened == ["http://y/"]
    monkeypatch.setattr(window, "app_browser", lambda: None)
    assert window.show("http://z/") and opened[-1] == "http://z/"


def test_without_a_desktop_no_browser_is_started(monkeypatch):
    monkeypatch.setattr(window.sys, "platform", "linux")
    monkeypatch.setattr(window.os, "name", "posix")
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "WSL_DISTRO_NAME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(window.webbrowser, "open", lambda _: pytest.fail("nothing should open"))
    assert window.show("http://127.0.0.1:1/") is False


def test_open_says_why_it_cannot(monkeypatch, capsys):
    monkeypatch.setattr(window, "show", lambda *_, **__: pytest.fail("nothing should open"))
    assert cli.main(["open", "--port", "70000"]) == 2
    with socket.create_server(("127.0.0.1", 0)) as taken:
        assert cli.main(["open", "--port", str(taken.getsockname()[1])]) == 2
    assert cli.main(["off"]) == 0
    assert cli.main(["open"]) != 0
    assert "second-brain on" in capsys.readouterr().err
