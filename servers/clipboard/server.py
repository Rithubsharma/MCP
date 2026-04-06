from mcp.server.fastmcp import FastMCP
import sqlite3
import subprocess
import hashlib
import threading
import time
from pathlib import Path
from datetime import datetime

# Constants
DB_DIR = Path.home() / ".clipboard_mcp"
DB_PATH = DB_DIR / "clipboard.db"
POLL_INTERVAL = 2
MAX_HISTORY = 10000

mcp = FastMCP("Clipboard Manager")

# --- Database ---

def _init_db():
    DB_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB_PATH))
    db.executescript("""
        CREATE TABLE IF NOT EXISTS clipboard_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            content     TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            timestamp   TEXT NOT NULL,
            pinned      INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS idx_history_timestamp ON clipboard_history(timestamp DESC);
        CREATE INDEX IF NOT EXISTS idx_history_hash ON clipboard_history(content_hash);

        CREATE TABLE IF NOT EXISTS snippets (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL UNIQUE,
            content     TEXT NOT NULL,
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_snippets_name ON snippets(name);
    """)
    db.close()


def _get_db() -> sqlite3.Connection:
    db = sqlite3.connect(str(DB_PATH))
    db.row_factory = sqlite3.Row
    return db


# --- Clipboard Polling ---

_lock = threading.Lock()


def _poll_clipboard():
    while True:
        try:
            result = subprocess.run(
                ["pbpaste"], capture_output=True, text=True, timeout=5
            )
            content = result.stdout
            if not content.strip():
                time.sleep(POLL_INTERVAL)
                continue

            content_hash = hashlib.sha256(content.encode()).hexdigest()
            now = datetime.now().isoformat(timespec="seconds")

            with _lock:
                db = _get_db()
                # Check last hash in DB to dedup across multiple instances
                last = db.execute(
                    "SELECT content_hash FROM clipboard_history ORDER BY id DESC LIMIT 1"
                ).fetchone()
                if last and last["content_hash"] == content_hash:
                    db.close()
                    time.sleep(POLL_INTERVAL)
                    continue

                db.execute(
                    "INSERT INTO clipboard_history (content, content_hash, timestamp) VALUES (?, ?, ?)",
                    (content, content_hash, now),
                )
                # Prune old unpinned entries
                db.execute(
                    """DELETE FROM clipboard_history
                       WHERE pinned = 0 AND id NOT IN (
                           SELECT id FROM clipboard_history ORDER BY timestamp DESC LIMIT ?
                       )""",
                    (MAX_HISTORY,),
                )
                db.commit()
                db.close()
        except Exception:
            pass
        time.sleep(POLL_INTERVAL)


# --- History Tools ---

@mcp.tool()
def get_clipboard() -> str:
    """Get the current macOS clipboard contents."""
    result = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5)
    return result.stdout


@mcp.tool()
def get_history(limit: int = 25, offset: int = 0) -> list[dict]:
    """Get recent clipboard history entries, newest first."""
    db = _get_db()
    rows = db.execute(
        "SELECT id, content, timestamp, pinned FROM clipboard_history ORDER BY timestamp DESC LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    db.close()
    return [
        {
            "id": r["id"],
            "content": r["content"][:200] + ("..." if len(r["content"]) > 200 else ""),
            "timestamp": r["timestamp"],
            "pinned": bool(r["pinned"]),
        }
        for r in rows
    ]


@mcp.tool()
def search_history(query: str, limit: int = 25) -> list[dict]:
    """Search clipboard history for entries containing the query string."""
    db = _get_db()
    rows = db.execute(
        "SELECT id, content, timestamp, pinned FROM clipboard_history WHERE content LIKE ? ORDER BY timestamp DESC LIMIT ?",
        (f"%{query}%", limit),
    ).fetchall()
    db.close()
    return [
        {
            "id": r["id"],
            "content": r["content"][:200] + ("..." if len(r["content"]) > 200 else ""),
            "timestamp": r["timestamp"],
            "pinned": bool(r["pinned"]),
        }
        for r in rows
    ]


@mcp.tool()
def delete_history_entry(entry_id: int) -> str:
    """Delete a clipboard history entry by ID."""
    with _lock:
        db = _get_db()
        cursor = db.execute("DELETE FROM clipboard_history WHERE id = ?", (entry_id,))
        db.commit()
        deleted = cursor.rowcount
        db.close()
    if deleted:
        return f"Deleted entry {entry_id}."
    return f"Entry {entry_id} not found."


# --- Snippet Tools ---

@mcp.tool()
def save_snippet(name: str, content: str) -> str:
    """Create or update a named snippet."""
    now = datetime.now().isoformat(timespec="seconds")
    with _lock:
        db = _get_db()
        existing = db.execute("SELECT id FROM snippets WHERE name = ?", (name,)).fetchone()
        if existing:
            db.execute(
                "UPDATE snippets SET content = ?, updated_at = ? WHERE name = ?",
                (content, now, name),
            )
        else:
            db.execute(
                "INSERT INTO snippets (name, content, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (name, content, now, now),
            )
        db.commit()
        db.close()
    action = "Updated" if existing else "Created"
    return f"{action} snippet '{name}'."


@mcp.tool()
def get_snippet(name: str) -> str:
    """Retrieve a snippet by name."""
    db = _get_db()
    row = db.execute("SELECT content FROM snippets WHERE name = ?", (name,)).fetchone()
    db.close()
    if row:
        return row["content"]
    raise ValueError(f"Snippet '{name}' not found.")


@mcp.tool()
def list_snippets(query: str = "") -> list[dict]:
    """List all snippets, optionally filtered by name."""
    db = _get_db()
    if query:
        rows = db.execute(
            "SELECT name, content, created_at, updated_at FROM snippets WHERE name LIKE ? ORDER BY name",
            (f"%{query}%",),
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT name, content, created_at, updated_at FROM snippets ORDER BY name"
        ).fetchall()
    db.close()
    return [
        {
            "name": r["name"],
            "content": r["content"][:100] + ("..." if len(r["content"]) > 100 else ""),
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]


@mcp.tool()
def delete_snippet(name: str) -> str:
    """Delete a snippet by name."""
    with _lock:
        db = _get_db()
        cursor = db.execute("DELETE FROM snippets WHERE name = ?", (name,))
        db.commit()
        deleted = cursor.rowcount
        db.close()
    if deleted:
        return f"Deleted snippet '{name}'."
    return f"Snippet '{name}' not found."


# --- Entry Point ---

if __name__ == "__main__":
    _init_db()
    poller = threading.Thread(target=_poll_clipboard, daemon=True)
    poller.start()
    mcp.run()
