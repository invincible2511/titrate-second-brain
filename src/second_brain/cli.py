"""The `second-brain` command."""

from __future__ import annotations

import argparse

import second_brain


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="second-brain",
        description="Notes on your own computer that your AI tools can find again.",
    )
    parser.add_argument("--version", action="version", version=f"second-brain {second_brain.__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
