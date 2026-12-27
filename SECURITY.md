# Security policy

## Reporting a vulnerability

Please report security problems privately through GitHub: open the repository's **Security** tab and choose **Report a vulnerability**. Do not open a public issue for a security problem.

Include what you found, how to reproduce it, and the version (`second-brain --version`). You will get a first reply within seven days, and fixes ship in a patch release with a security advisory.

## Supported versions

Before version 1.0, only the latest release receives fixes.

## Scope

Titrate Second Brain runs on your machine. The areas that matter most are:

- the MCP server, which must never read or write files outside the notes folder and the folders you add to it;
- setup and uninstall, which edit other tools' settings files;
- the recall hook, which runs on every request in Claude Code.
