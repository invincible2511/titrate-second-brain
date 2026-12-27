"""The `second-brain` command. It loads nothing else until a command needs it, because the recall hook starts here."""

from __future__ import annotations

import argparse
import json
import sys

import second_brain

HTTP_PORT = 8768  # `second-brain mcp --http`; Titrate uses 8766 and 8767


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
    try:
        return serve(address)
    except ModuleNotFoundError as exc:
        if not (exc.name == "mcp" or (exc.name or "").startswith("mcp.")):
            raise
        return _fail('the MCP server needs an extra package. Install it with: pip install "titrate-second-brain[mcp]"')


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="second-brain",
                                     description="Notes on your own computer that your AI tools can find again.")
    parser.add_argument("--version", action="version", version=f"second-brain {second_brain.__version__}")
    sub = parser.add_subparsers(dest="command", metavar="command", parser_class=_Parser)
    sub.add_parser("on", help="turn the second brain on")
    sub.add_parser("off", help="turn it off; your notes stay where they are")
    recall = sub.add_parser("recall", help="turn note pointers in the Claude Code hook on or off (on by default)")
    recall.add_argument("state", choices=["on", "off"], help="on or off")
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
    imp = sub.add_parser("import", help="copy the notes of another memory folder into yours")
    imp.add_argument("path", help="the other memory folder, the one holding notes/ and index.db")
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
        action.set_defaults(func=cmd_notes)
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
    parser = build_parser()
    args = _parse(parser, list(sys.argv[1:] if argv is None else argv))
    if isinstance(args, int):
        return args
    if not args.command:
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
