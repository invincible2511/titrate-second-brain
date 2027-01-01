"""The names people see. Titrate uses this engine too and sets its own here, so messages name a command that exists.

Read them when they are needed (product.COMMAND), never import the value.
"""

NAME = "second-brain"             # in front of messages, and the MCP server's name
TITLE = "Titrate Second Brain"
PACKAGE = "titrate-second-brain"
COMMAND = "second-brain"          # what a memory command starts with, as in `second-brain check`
SERVE = "second-brain mcp"        # what starts the MCP server
FOLDER = "second-brain"           # the settings and cache folders
SETTINGS = "second-brain.toml"    # the settings file in it
PROJECT = "second-brain.toml"     # the file at a project's root that names its team notes
ON = True                         # on without a setting; Titrate asks first
