"""The `second-brain` command. It loads nothing else until a command needs it, because the recall hook starts here."""

from __future__ import annotations

import argparse
import json
import os
import sys

import second_brain

HTTP_PORT = 8768  # `second-brain mcp --http`; the notes window uses 8769, and Titrate 8766 and 8767


def _fail(message: str, code: int = 2) -> int:
    print(f"second-brain: {message}", file=sys.stderr)
    return code


def cmd_notes(args: argparse.Namespace) -> int:
    from .commands import run

    return run(args)


def cmd_doctor(args: argparse.Namespace) -> int:
    from .doctor import render, report

    data = report()
    print(json.dumps(data, indent=2) if args.json else render(data))
    return 0


def _ask_yes(question: str) -> bool:
    try:
        return sys.stdin.isatty() and input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def cmd_setup(args: argparse.Namespace) -> int:
    from .config import SettingsError
    from .wizard import Cancelled, interactive, run

    if not interactive():
        return _fail("setup asks questions, so it needs a terminal; use `second-brain connect --yes` in scripts")
    try:
        return run()
    except SettingsError as exc:
        return _fail(str(exc))
    except Cancelled:   # every question comes before the first change
        print("\nNothing changed.")
        return 1
    except KeyboardInterrupt:
        print("\nStopped. To see what is connected: second-brain doctor")
        return 1


def cmd_connect(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .config import SettingsError
    from .connect import COMMANDS, NAME, connect, find_executable, notes_to_reuse, plan, report_lines
    from .files import display_path, notes_text

    home, exe = Path.home(), args.exe and str(Path(args.exe).absolute())
    if exe and Path(exe).stem.lower() not in COMMANDS:   # uninstall finds its entries by this name
        return _fail(f"--exe must be a command called {NAME}, not {Path(exe).name}")
    if not exe:
        exe, reason = find_executable()
        if not exe:
            return _fail(reason)
    try:
        found = notes_to_reuse()
    except SettingsError as exc:
        return _fail(str(exc))
    steps = plan(home, hook=args.hook, mcp=args.mcp)
    print("This will:" if steps else "No supported AI tools found to connect.")
    for step in steps:
        print(f"  - {step}")
    if args.dry_run or not steps:
        return 0
    if not args.yes and not _ask_yes("Go ahead?"):
        print("Nothing changed." if sys.stdin.isatty() else "Nothing changed. To go ahead without a question, add --yes.")
        return 1
    print("\n".join(report_lines(connect(home, exe, hook=args.hook, mcp=args.mcp))))
    if found:
        print(f"Titrate already keeps {notes_text(found['notes'])} in {display_path(found['folder'])}; to use them here too, "
              "run: second-brain setup")
    return 0


def cmd_uninstall(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .config import load_manifest
    from .connect import connections, memory_folders, uninstall
    from .files import display_path

    delete, notes = args.delete_data, args.delete_notes
    if notes and not delete:
        return _fail("--delete-notes goes with --delete-data")
    if not args.keep_data and not delete:
        from .wizard import choose_uninstall, interactive

        if not interactive():
            return _fail("say --keep-data or --delete-data")
        own = [(count, folder) for folder, count, inside in memory_folders() if inside]
        try:
            choice = choose_uninstall(notes=(sum(c for c, _ in own), display_path(own[0][1])) if own else None)
        except KeyboardInterrupt:
            choice = None
        if choice is None:
            print("Nothing changed.")
            return 1
        delete, notes = choice != "keep", choice == "delete-notes"
    elif delete and not args.yes and not _ask_yes(
            f"Delete your settings{' and your notes' if notes else ''}? This cannot be undone."):
        print("Nothing changed.")
        return 1
    from .program import way

    remove = way(_program())["remove"]   # asked first: what tells it may be gone afterwards
    print("\n".join(uninstall(delete_data=delete, delete_notes=notes)))
    if load_manifest()["changes"]:   # something is still connected
        return 1
    left = [place for place, on in connections(Path.home()).items() if on]
    if left:   # the plugin, or an entry added by hand
        print(f"Still connected: {', '.join(left)}. Take it out there before you remove the program.")
        if "Claude Code plugin" in left:
            print("In Claude Code: /plugin uninstall second-brain@titrate-second-brain")
    elif remove:
        print(f"Your AI tools no longer use the second brain. To remove the program too, close them and run: {remove}")
    return 0


def cmd_hook(args: argparse.Namespace) -> int:
    from .hooks import claude_code

    if args.event:
        return 0   # an event from a newer release: doing nothing beats blocking it
    try:
        out = claude_code(sys.stdin.read())
        if out:
            print(out)
    except Exception:
        pass  # a hook must never block the user's request
    return 0


def parse_address(text: str) -> tuple[str, int]:
    """`--http [HOST:]PORT`, or HOST alone for the default port. Loopback only, since the server has no
    authentication; localhost becomes 127.0.0.1, so a name lookup can never point it at another address."""
    import ipaddress

    wrong = ValueError(f"--http takes [HOST:]PORT, HOST or PORT, with a port from 1 to 65535, not {text!r}")
    if text.startswith("["):
        host, _, rest = text[1:].partition("]")
        if rest and not rest.startswith(":"):
            raise wrong
        port = rest[1:]
    elif text.count(":") == 1:
        host, _, port = text.partition(":")
    elif text.isascii() and text.isdigit():
        host, port = "", text
    else:
        host, port = text, ""  # a name, an IPv4 address or a bare IPv6 address
    host = host or "127.0.0.1"
    if host.lower() == "localhost":
        host = "127.0.0.1"
    port = port or str(HTTP_PORT)
    if not (port.isascii() and port.isdigit() and 0 < int(port) < 65536):
        raise wrong
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if not loopback:
        raise ValueError(f"refusing to listen on {host}: the HTTP server has no authentication, so it only listens "
                         "on this machine (127.0.0.1, ::1 or localhost)")
    return host, int(port)


def cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import main as serve

    try:
        address = None if args.http is None else parse_address(args.http)
    except ValueError as exc:
        return _fail(str(exc))
    return serve(address)


class _ReadArgumentError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    # `second-brain read` answers in JSON, bad arguments included, for the programs that call it
    json_errors = False

    def error(self, message: str) -> None:
        if self.json_errors:
            raise _ReadArgumentError(message)
        super().error(message)


def _days(text: str) -> int:
    try:
        n = int(text)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError("must be a whole number of days, 1 or more")
    return n


def cmd_open(args: argparse.Namespace) -> int:
    from .commands import MemoryOff, SettingsError, _bad_settings, _config
    from .ui import server, window
    from .ui.api import NotesApi, page, state

    def show(address: str) -> None:
        if args.no_open or not window.show(address, app=not args.browser):
            print(f"Open this address within two minutes. It works once: {address}", flush=True)

    if args.port is not None and not 0 < args.port < 65536:
        return _fail("--port must be a number from 1 to 65535")
    try:
        cfg = _config()
    except MemoryOff as exc:
        return _fail(str(exc))
    except (SettingsError, ValueError) as exc:
        return _fail(_bad_settings(exc))
    address = server.running(page(), state(cfg)) if args.port is None else None
    if address:
        print("Your notes are open already.")
        show(address)
        return 0
    api = NotesApi(cfg)
    try:
        try:
            started = server.start(page(), api, args.port)
        except OSError as exc:
            return _fail(f"port {args.port} cannot be used: {exc.strerror or exc}")
        print("Your notes are open. Close them with Ctrl+C; this also stops half an hour after the page is closed.", flush=True)
        server.serve(started, lambda: show(started.address()))
    finally:
        api.memory.close()
    return 0


def _program():
    from .connect import find_executable
    from .product import COMMAND, TITLE
    from .program import Program

    return Program(TITLE, "titrate-second-brain", COMMAND, second_brain.__version__, __file__, lambda: find_executable()[0] or "")


def cmd_update(args: argparse.Namespace) -> int:
    from .program import update

    return update(_program(), lambda: args.yes or _ask_yes("Go ahead?"))


def cmd_home(parser: argparse.ArgumentParser) -> int:
    from . import home

    def do(*words: str) -> int:
        args = parser.parse_args(words)
        return args.func(args)

    return home.run({"open": lambda: do("open"), "add": lambda text: do("add", "--", text), "setup": lambda: do("setup"),
                     "doctor": lambda: do("doctor"), "update": lambda: do("update")})


GROUPS = (("Every day", ("open", "add", "forget", "review", "update")),
          ("Set up", ("setup", "connect", "on", "off", "recall", "meaning", "doctor", "uninstall")),
          ("Look after your notes", ("check", "backup", "drill", "import", "rebuild")),
          ("For scripts and your AI tools", ("read", "where", "mcp", "hook")))


class _Main(argparse.ArgumentParser):
    """The first page of help, with the commands in groups instead of one long list."""

    def format_help(self) -> str:
        import shutil
        import textwrap

        from .look import paint

        about = {a.dest: a.help or "" for x in self._actions if isinstance(x, argparse._SubParsersAction) for a in x._choices_actions}
        columns = min(100, max(50, shutil.get_terminal_size().columns - 1))
        lines = [paint("Titrate Second Brain", "bold", "brand") + ": notes on your own computer that your AI tools can find again.",
                 "", "  second-brain            your home screen, or the guided setup the first time",
                 "  second-brain <command>  one of these; add --help to see its options"]
        for title, names in GROUPS:
            lines += ["", paint(title, "bold")]
            for name in names:
                first, *rest = textwrap.wrap(about.get(name, ""), columns - 13) or [""]
                lines += [f"  {name:<10} {first}", *(" " * 13 + line for line in rest)]
        return "\n".join([*lines, "", "  --version  show the version", ""])


class _Version(argparse.Action):
    """Looks the version up only when asked: that takes longer than all the rest of the hook, which starts here too."""

    def __call__(self, parser, *_) -> None:
        print(f"second-brain {second_brain.__version__}")
        parser.exit()


def build_parser() -> argparse.ArgumentParser:
    parser = _Main(prog="second-brain")
    parser.add_argument("--version", action=_Version, nargs=0, help="show program's version number and exit")
    sub = parser.add_subparsers(dest="command", metavar="command", parser_class=_Parser)
    setup = sub.add_parser("setup", help="guided setup: connect your AI tools")
    setup.set_defaults(func=cmd_setup)
    update = sub.add_parser("update", help="update the second brain, however it was installed")
    update.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    update.set_defaults(func=cmd_update)
    connect = sub.add_parser("connect", help="connect the AI tools found on this machine, without the questions")
    connect.add_argument("--no-hook", dest="hook", action="store_false", help="skip the Claude Code recall hook")
    connect.add_argument("--no-mcp", dest="mcp", action="store_false", help="skip the MCP server")
    connect.add_argument("--exe", help="path of the second-brain command (default: found on PATH)")
    connect.add_argument("--dry-run", action="store_true", help="show what would change and stop")
    connect.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    connect.set_defaults(func=cmd_connect)
    window = sub.add_parser("open", help="open your notes in a window: read, search, add, change and forget them")
    window.add_argument("--browser", action="store_true", help="open a normal browser tab instead of a window of its own")
    window.add_argument("--no-open", action="store_true", help="only print the address")
    window.add_argument("--port", type=int, metavar="N", help="the port to use (default: 8769, or a free one)")
    window.set_defaults(func=cmd_open)
    add = sub.add_parser("add", help="save a note, from the words you give or from piped text")
    add.add_argument("text", nargs="*", help="the note; leave it out to read piped text")
    add.add_argument("--file", metavar="PATH", help="save the text of this file")
    add.add_argument("--title", help="its title (default: a heading, or the first line)")
    add.add_argument("--type", help="its type, such as decision or runbook")
    add.add_argument("--tags", metavar="A,B", help="its tags, separated by commas")
    place = add.add_mutually_exclusive_group()
    place.add_argument("--global", dest="globally", action="store_true", help="for every project (default: this folder's project,"
                       " if it is one)")
    place.add_argument("--team", action="store_true", help="into the project's shared notes folder")
    add.add_argument("--anyway", action="store_true", help="save it even when a note already says the same")
    forget = sub.add_parser("forget", help="move a note to the trash folder, or put one back")
    forget.add_argument("note", nargs="*", help="its title, file name or id")
    which = forget.add_mutually_exclusive_group()
    which.add_argument("--undo", action="store_true", help="put back the latest forgotten note, or the one you name")
    which.add_argument("--list", action="store_true", help="show the forgotten notes")
    sub.add_parser("on", help="turn the second brain on")
    sub.add_parser("off", help="turn it off; your notes stay where they are")
    recall = sub.add_parser("recall", help="turn note pointers in the Claude Code hook on or off (on by default)")
    recall.add_argument("state", choices=["on", "off"], help="on or off")
    meaning = sub.add_parser("meaning", help="also find notes that share no words with the question (off by default, a download)")
    meaning.add_argument("state", choices=["on", "off"], help="on or off")
    meaning.add_argument("--yes", action="store_true", help="download without asking")
    where = sub.add_parser("where", help="the namespace a folder's notes belong to")
    where.add_argument("dir", nargs="?", default=".", help="the folder (default: this one)")
    sub.add_parser("check", help="integrity check, note counts and free space")
    sub.add_parser("rebuild", help="recreate the index from the notes (no server may be running)")
    sub.add_parser("backup", help="copy every note and a snapshot of the index to backup_dir")
    sub.add_parser("drill", help="restore check: the latest snapshot opens and every note has a backup copy")
    review = sub.add_parser("review", help="read-only report: notes that may need a better title, a"
                                " replacement or a merge, and what recall costs and gives")
    review.add_argument("--json", action="store_true", help="the report as JSON, for AI tools and scripts")
    review.add_argument("--days", type=_days, metavar="N", help="list notes not opened for N days (default: fade_days,"
                        " or 180 when fading is off)")
    imp = sub.add_parser("import", help="copy the notes of another memory folder, or of a backup, into yours")
    imp.add_argument("path", help="the other memory folder, the one holding notes/ and index.db, or a backup_dir")
    read = sub.add_parser("read", help="read-only JSON view of the notes (works beside a running server)")
    read.json_errors = True
    ops = read.add_subparsers(dest="op", required=True, parser_class=_Parser, help="meta, list, search or get")
    ops.add_parser("meta", help="counts per namespace and type")
    listing = ops.add_parser("list", help="newest notes first, with paging")
    search = ops.add_parser("search", help="keyword search with snippets")
    search.add_argument("--q", required=True, metavar="TEXT", help="the words to look for")
    get = ops.add_parser("get", help="one note by id, its text capped at one million characters")
    get.add_argument("--id", required=True, metavar="ID", help="the id from list or search")
    for op in (listing, search, get):
        op.add_argument("--ns", action="append", default=[], metavar="NS", help="namespace (repeatable; default all)")
    for op in (listing, search):
        op.add_argument("--type", metavar="T", help='only notes of this type ("" for notes with none)')
        op.add_argument("--limit", type=int, default=50 if op is listing else 10, metavar="N",
                        help="at most this many, up to " + ("200 (default 50)" if op is listing else "50 (default 10)"))
        op.add_argument("--superseded", action="store_true", help="include notes superseded by a newer one")
    listing.add_argument("--offset", type=int, default=0, metavar="N", help="skip this many, for the next page")
    for op in ops.choices.values():
        op.json_errors = True
    for action in sub.choices.values():
        if action.get_default("func") is None:
            action.set_defaults(func=cmd_notes)
    uninst = sub.add_parser("uninstall", help="disconnect your AI tools; your notes stay unless you say otherwise")
    keep = uninst.add_mutually_exclusive_group()
    keep.add_argument("--keep-data", action="store_true", help="only disconnect; keep your settings and notes")
    keep.add_argument("--delete-data", action="store_true", help="also delete your settings, not your notes")
    uninst.add_argument("--delete-notes", action="store_true", help="with --delete-data, also delete your notes")
    uninst.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    uninst.set_defaults(func=cmd_uninstall)
    doctor = sub.add_parser("doctor", help="show what it costs your AI tools in tokens, and whether it is healthy")
    doctor.add_argument("--json", action="store_true", help="print JSON")
    doctor.set_defaults(func=cmd_doctor)
    hook = sub.add_parser("hook", help="run as an AI tool hook (reads the event from stdin)")
    hook.add_argument("tool", choices=["claude-code"])
    hook.add_argument("event", nargs="?", help="the Claude Code event (default: a prompt)")
    hook.set_defaults(func=cmd_hook)
    serve = sub.add_parser("mcp", help="run as an MCP server over stdio")
    serve.add_argument("--http", nargs="?", const="", metavar="[HOST:]PORT",
                       help=f"serve over HTTP at /mcp instead, one server for every AI tool on this machine "
                            f"(default 127.0.0.1:{HTTP_PORT}; loopback addresses only)")
    serve.set_defaults(func=cmd_mcp)
    return parser


def _use_utf8() -> None:
    # Windows consoles default to a legacy code page; AI tools send and expect UTF-8.
    for stream, errors in ((sys.stdin, "strict"), (sys.stdout, "replace"), (sys.stderr, "replace")):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors=errors)


def _parse(parser: argparse.ArgumentParser, argv: list[str]) -> argparse.Namespace | int:
    if [w for w in argv if not w.startswith("-")][:1] != ["read"]:
        return parser.parse_args(argv)
    try:
        return parser.parse_args(argv)
    except (argparse.ArgumentError, _ReadArgumentError) as exc:
        message = f"bad arguments: {exc}"
    except SystemExit as exc:
        if exc.code == 0:   # --help
            raise
        message = "bad arguments: unrecognized arguments"
    print(json.dumps({"ok": False, "error": message}))
    return 1


def main(argv: list[str] | None = None) -> int:
    _use_utf8()
    # Windows starts a program from the current folder before those on PATH; so do the commands started here, in turn
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    # On Windows second-brain.exe is also an archive on this list. Python would open it to look for packages and keep it open,
    # and then no update could replace it as long as an AI tool runs `second-brain mcp`.
    if sys.path and sys.path[0].lower().endswith(".exe"):
        del sys.path[0]
    parser = build_parser()
    args = _parse(parser, list(sys.argv[1:] if argv is None else argv))
    if isinstance(args, int):
        return args
    if not args.command:
        from .wizard import interactive

        if interactive():   # a bare `second-brain`, or `uvx titrate-second-brain`: the guided setup once, then the home screen
            from .home import is_set_up

            return cmd_home(parser) if is_set_up() else cmd_setup(args)
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
