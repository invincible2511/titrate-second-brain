---
title: "Download a local second brain for AI tools"
description: "Download the latest Titrate Second Brain, or install it with one line, uv, pip or npm on Windows, macOS, Linux and WSL. Free, with no account."
---

# Download Titrate Second Brain

The latest version is **{{ version }}**, released on {{ date }}. [What is new](project/changelog.md)

## Install it

=== "Windows"

    ```powershell
    powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/invincible2511/titrate-second-brain/main/install.ps1 | iex"
    ```

=== "macOS, Linux, WSL"

    ```bash
    curl -LsSf https://raw.githubusercontent.com/invincible2511/titrate-second-brain/main/install.sh | sh
    ```

=== "uv"

    ```bash
    uv tool install titrate-second-brain
    ```

=== "pipx or pip"

    Needs Python 3.11 or newer.

    ```bash
    pipx install titrate-second-brain    # or pip, inside a virtual environment or on Windows
    ```

    On macOS and newer Linux systems, `pip` on its own stops with `externally-managed-environment`. Use [pipx](https://pipx.pypa.io/), uv or the one-line installer.

=== "npm"

    Starts the guided setup. It needs Node.js 18 or newer and [uv](https://docs.astral.sh/uv/).

    ```bash
    npx titrate-second-brain
    ```

=== "Claude Code plugin"

    Run this inside Claude Code. It needs [uv](https://docs.astral.sh/uv/).

    ```text
    /plugin install second-brain --marketplace invincible2511/titrate-second-brain
    ```

[Get started](get-started.md) goes on from here.

## Files of this release

{{ files }}

To install from a downloaded file, give its path instead of the name: `uv tool install "./titrate_second_brain-{{ version }}-py3-none-any.whl"`.

Every release is also on [GitHub](https://github.com/invincible2511/titrate-second-brain/releases), [PyPI](https://pypi.org/project/titrate-second-brain/) and [npm](https://www.npmjs.com/package/titrate-second-brain).
