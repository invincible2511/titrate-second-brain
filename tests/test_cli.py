import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from second_brain import cli

PROJECT = tomllib.loads((Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def test_the_version_is_the_package_version(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"second-brain {PROJECT['version']}"


def test_no_arguments_outside_a_terminal_shows_the_help(capsys):
    assert cli.main([]) == 0
    assert "usage: second-brain" in capsys.readouterr().out


def test_it_runs_as_a_module():
    out = subprocess.run([sys.executable, "-m", "second_brain", "--version"], capture_output=True, text=True, check=True)
    assert out.stdout.startswith("second-brain ")


def test_importing_the_package_stays_cheap():
    # importlib.metadata costs over 100 ms, which the recall hook cannot afford.
    code = "import sys; from second_brain import cli; cli.build_parser(); sys.exit('importlib.metadata' in sys.modules)"
    assert subprocess.run([sys.executable, "-S", "-c", f"import sys; sys.path[:0] = {sys.path!r}; {code}"]).returncode == 0
