from __future__ import annotations

import argparse
import json
import logging
import sqlite3
import sys
from collections.abc import Iterable
from contextlib import closing
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

VALID_TYPES = frozenset({"folder", "file"})

SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
    id         INTEGER PRIMARY KEY,
    parent_id  INTEGER REFERENCES nodes(id) ON DELETE CASCADE,
    name       TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    type       TEXT    NOT NULL CHECK (type IN ('folder', 'file')),
    position   INTEGER NOT NULL,          -- keeps the original order
    UNIQUE (parent_id, name)
);

-- UNIQUE treats NULLs as distinct, so guard top-level names separately.
CREATE UNIQUE INDEX IF NOT EXISTS ux_nodes_root_name
    ON nodes(name) WHERE parent_id IS NULL;

CREATE INDEX IF NOT EXISTS ix_nodes_parent ON nodes(parent_id);

-- A file can never have children.
CREATE TRIGGER IF NOT EXISTS trg_parent_must_be_folder
BEFORE INSERT ON nodes
WHEN NEW.parent_id IS NOT NULL
 AND (SELECT type FROM nodes WHERE id = NEW.parent_id) <> 'folder'
BEGIN
    SELECT RAISE(ABORT, 'parent must be a folder');
END;

-- Full path for every node, rebuilt on demand.
CREATE VIEW IF NOT EXISTS node_paths AS
WITH RECURSIVE tree(id, parent_id, name, type, depth, path, sort_key) AS (
    SELECT id, parent_id, name, type, 0, name,
           printf('%06d', position)
    FROM nodes WHERE parent_id IS NULL
    UNION ALL
    SELECT n.id, n.parent_id, n.name, n.type, t.depth + 1,
           t.path || '/' || n.name,
           t.sort_key || '.' || printf('%06d', n.position)
    FROM nodes AS n
    JOIN tree AS t ON n.parent_id = t.id
)
SELECT id, parent_id, name, type, depth, path, sort_key FROM tree;
"""


class InvalidNodeError(ValueError):
    """Raised when the input JSON does not match the expected shape."""


def load_json(path: Path) -> list[dict[str, Any]]:
    """Read the JSON file and make sure the top level is a list."""
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise InvalidNodeError("top-level JSON value must be a list of nodes")
    return data


def validate_node(node: Any, where: str) -> None:
    """Check one node before it touches the database."""
    if not isinstance(node, dict):
        raise InvalidNodeError(f"{where}: node must be an object")

    name = node.get("name")
    node_type = node.get("type")

    if not isinstance(name, str) or not name.strip():
        raise InvalidNodeError(f"{where}: 'name' must be a non-empty string")
    if node_type not in VALID_TYPES:
        raise InvalidNodeError(f"{where}: 'type' must be one of {sorted(VALID_TYPES)}")
    if node_type == "file" and node.get("children"):
        raise InvalidNodeError(f"{where}: a file cannot have children")
    if "children" in node and not isinstance(node["children"], list):
        raise InvalidNodeError(f"{where}: 'children' must be a list")


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def insert_tree(conn: sqlite3.Connection, nodes: Iterable[dict[str, Any]]) -> int:
    """Insert the whole tree iteratively (no recursion limit). Returns row count."""
    stack = [(node, None, pos, f"[{pos}]") for pos, node in enumerate(nodes)]
    stack.reverse()
    inserted = 0

    while stack:
        node, parent_id, position, where = stack.pop()
        validate_node(node, where)

        cursor = conn.execute(
            "INSERT INTO nodes (parent_id, name, type, position) VALUES (?, ?, ?, ?)",
            (parent_id, node["name"].strip(), node["type"], position),
        )
        inserted += 1

        children = node.get("children") or []
        for child_pos in range(len(children) - 1, -1, -1):
            stack.append(
                (children[child_pos], cursor.lastrowid, child_pos,
                 f"{where}.children[{child_pos}]")
            )

    return inserted


def build_database(json_path: Path, db_path: Path, overwrite: bool = True) -> int:
    """Create the database file from the JSON. Everything runs in one transaction."""
    data = load_json(json_path)

    if db_path.exists():
        if not overwrite:
            raise FileExistsError(f"{db_path} already exists (use --overwrite)")
        db_path.unlink()

    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        create_schema(conn)
        with conn:
            count = insert_tree(conn, data)

    logger.info("Inserted %d nodes into %s", count, db_path)
    return count


def print_tree(db_path: Path) -> None:
    """Show the stored tree, read back from the database (depth-first order)."""
    with closing(sqlite3.connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT depth, name, type FROM node_paths ORDER BY sort_key"
        ).fetchall()
    for depth, name, node_type in rows:
        suffix = "/" if node_type == "folder" else ""
        print(f"{'    ' * depth}{name}{suffix}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("json_file", type=Path, help="input JSON (Appendix A)")
    parser.add_argument("db_file", type=Path, help="output SQLite database")
    parser.add_argument("--no-overwrite", action="store_true",
                        help="fail if the database file already exists")
    parser.add_argument("--print-tree", action="store_true",
                        help="print the tree read back from the database")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = parse_args(argv)

    try:
        build_database(args.json_file, args.db_file, overwrite=not args.no_overwrite)
    except (OSError, json.JSONDecodeError, InvalidNodeError, sqlite3.Error) as exc:
        logger.error("%s", exc)
        return 1

    if args.print_tree:
        print_tree(args.db_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())