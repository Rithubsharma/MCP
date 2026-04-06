# MCP Servers

A collection of personal MCP (Model Context Protocol) servers built with [FastMCP](https://github.com/modelcontextprotocol/python-sdk).

## Structure

```
servers/
├── calculator/    # Basic math operations
└── clipboard/     # Clipboard history & snippets manager
```

Each server is self-contained with its own `pyproject.toml`, `uv.lock`, and `.mcp.json`.

## Servers

### Calculator

Basic math tools: add, subtract, multiply, divide, power, sqrt, percentage.

```bash
uv run --directory servers/calculator python server.py
```

### Clipboard Manager

Automatically captures clipboard history and lets you save named snippets. Data is stored locally in SQLite at `~/.clipboard_mcp/clipboard.db`.

**Tools:**

| Tool | Description |
|------|-------------|
| `get_clipboard` | Get current clipboard contents |
| `get_history` | List recent clipboard entries |
| `search_history` | Search clipboard history by keyword |
| `delete_history_entry` | Delete a history entry |
| `save_snippet` | Create/update a named snippet |
| `get_snippet` | Retrieve a snippet by name |
| `list_snippets` | List all saved snippets |
| `delete_snippet` | Delete a snippet |

```bash
uv run --directory servers/clipboard python server.py
```

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager
- macOS (clipboard server uses `pbpaste`)

## Testing with MCP Inspector

```bash
npx @modelcontextprotocol/inspector uv run --directory servers/clipboard python server.py
```

Then open the URL printed in the terminal to test tools from the browser.

## Adding a New Server

1. Create a new folder under `servers/`
2. Add a `pyproject.toml` with `mcp[cli]` as a dependency
3. Add a `server.py` with your FastMCP tools
4. Run `uv lock` to generate the lock file
5. Add an entry to the root `.mcp.json`
