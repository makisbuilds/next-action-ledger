#!/usr/bin/env python3
"""A small SQLite ledger. Dates are local calendar dates supplied by the caller."""
import argparse
from contextlib import closing
from datetime import date
import json
import os
from pathlib import Path
import sqlite3
import sys
import unicodedata

STATES = ("next", "waiting", "done", "cancelled")
SCHEMA = """
CREATE TABLE IF NOT EXISTS project (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS action (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, key TEXT NOT NULL,
  project_id INTEGER REFERENCES project(id), due TEXT, owner TEXT,
  status TEXT NOT NULL DEFAULT 'next' CHECK(status IN ('next','waiting','done','cancelled')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS active_key ON action(key, coalesce(project_id,0))
  WHERE status IN ('next','waiting');
"""
SCHEMA_STATEMENTS = tuple(part.strip() for part in SCHEMA.split(";") if part.strip())
BASE = """SELECT a.id,a.title,p.name AS project,a.due,a.owner,a.status,
                 a.created_at,a.updated_at
          FROM action a LEFT JOIN project p ON a.project_id=p.id"""
ORDER = " ORDER BY a.due IS NULL, a.due, a.id"

def clean(value):
    value = " ".join(value.split())
    if not value or len(value) > 500 or any(unicodedata.category(c) in {"Cc", "Cf"} for c in value):
        raise argparse.ArgumentTypeError("Use 1 to 500 characters of plain text without control or format characters")
    return value

def iso(value):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Expected YYYY-MM-DD")

def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, help="Explicit file; overrides NEXT_ACTION_LEDGER_DB")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    proj = sub.add_parser("project")
    proj.add_argument("name", type=clean)
    sub.add_parser("projects")
    c = sub.add_parser("capture")
    c.add_argument("title", type=clean)
    c.add_argument("--project", type=clean)
    c.add_argument("--due", type=iso)
    c.add_argument("--owner", type=clean)
    c.add_argument("--status", choices=("next", "waiting"), default="next")
    u = sub.add_parser("update")
    u.add_argument("id", type=int)
    u.add_argument("--status", choices=STATES)
    u.add_argument("--title", type=clean)
    g = u.add_mutually_exclusive_group()
    g.add_argument("--owner", type=clean)
    g.add_argument("--clear-owner", action="store_true")
    g = u.add_mutually_exclusive_group()
    g.add_argument("--due", type=iso)
    g.add_argument("--clear-due", action="store_true")
    show = sub.add_parser("show")
    show.add_argument("id", type=int)
    ls = sub.add_parser("list")
    ls.add_argument("--status", choices=STATES + ("active", "all"), default="active")
    f = sub.add_parser("focus")
    f.add_argument("--through", required=True, type=iso)
    return p

def path_for(a):
    explicit = a.db or os.getenv("NEXT_ACTION_LEDGER_DB")
    if explicit:
        return Path(explicit).expanduser().resolve()
    here = Path.cwd()
    for root in (here, *here.parents):
        if (root / ".git").exists():
            return root / ".next-action-ledger" / "ledger.sqlite3"
        if (root / ".next-action-ledger" / "ledger.sqlite3").is_file():
            return root / ".next-action-ledger" / "ledger.sqlite3"
    raise ValueError("No workspace found. Run inside a Git checkout or use --db to select a private database.")

def active_duplicate(db, key, pid, exclude=None):
    return db.execute(
        "SELECT id FROM action WHERE project_id IS ? AND key=? "
        "AND status IN ('next','waiting') AND id IS NOT ?",
        (pid, key, exclude)).fetchone()

def project_id(db, name):
    db.execute("INSERT OR IGNORE INTO project(name,key) VALUES (?,?)", (name, name.casefold()))
    return db.execute("SELECT id FROM project WHERE key=?", (name.casefold(),)).fetchone()[0]

def action(db, number):
    row = db.execute(BASE + " WHERE a.id=?", (number,)).fetchone()
    if row is None:
        raise ValueError("No action with that ID")
    return dict(row)

def rows(db, where="", args=()):
    return [dict(r) for r in db.execute(BASE + where + ORDER, args)]

def run(db, a):
    if a.cmd == "init":
        return {"initialized": True}
    if a.cmd == "project":
        return dict(db.execute("SELECT id,name FROM project WHERE id=?", (project_id(db, a.name),)).fetchone())
    if a.cmd == "projects":
        return [dict(r) for r in db.execute("SELECT id,name FROM project ORDER BY name")]
    if a.cmd == "capture":
        key = a.title.casefold()
        pid = project_id(db, a.project) if a.project else None
        prev = active_duplicate(db, key, pid)
        number = prev[0] if prev else db.execute(
            "INSERT INTO action(title,key,project_id,due,owner,status) VALUES (?,?,?,?,?,?)",
            (a.title, key, pid, a.due, a.owner, a.status)).lastrowid
        return {"created": prev is None, "action": action(db, number)}
    if a.cmd == "update":
        previous = action(db, a.id)
        if not (a.status or a.title or a.owner or a.clear_owner or a.due or a.clear_due):
            raise ValueError("Supply at least one change")
        title = a.title if a.title is not None else previous["title"]
        status = a.status or previous["status"]
        owner = None if a.clear_owner else (a.owner or previous["owner"])
        due = None if a.clear_due else (a.due or previous["due"])
        if (title, status, owner, due) == tuple(previous[k] for k in ("title", "status", "owner", "due")):
            return previous
        key, pid = db.execute("SELECT key,project_id FROM action WHERE id=?", (a.id,)).fetchone()
        if a.title is not None:
            key = title.casefold()
        if status in ("next", "waiting"):
            duplicate = active_duplicate(db, key, pid, exclude=a.id)
            if duplicate:
                raise ValueError(f"An active action with this title already exists (#{duplicate[0]})")
        db.execute("UPDATE action SET title=?, key=?, status=?, owner=?, due=?,"
                   " updated_at=CURRENT_TIMESTAMP WHERE id=?",
                   (title, key, status, owner, due, a.id))
        return action(db, a.id)
    if a.cmd == "show":
        return action(db, a.id)
    active = " WHERE a.status IN ('next','waiting')"
    if a.cmd == "focus":
        return {"through": a.through, "due": rows(db, active + " AND a.due<=?", (a.through,)),
                "undated": rows(db, active + " AND a.due IS NULL")}
    if a.status == "active":
        return rows(db, active)
    if a.status == "all":
        return rows(db)
    return rows(db, " WHERE a.status=?", (a.status,))

def require_supported_schema(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version != 0:
        raise ValueError(f"This ledger build does not support schema v{version}; use a compatible build")

def main():
    a = parser().parse_args()
    try:
        os.umask(0o077)
        path = path_for(a)
        if a.cmd in {"init", "capture", "project", "update"}:
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path, timeout=10)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE")
                require_supported_schema(db)
                for statement in SCHEMA_STATEMENTS:
                    db.execute(statement)
                result = run(db, a)
                if a.cmd == "init":
                    result["db"] = str(path)
                db.commit()
        elif not path.is_file():
            if a.cmd == "show":
                raise ValueError("No action with that ID")
            result = {"through": a.through, "due": [], "undated": []} if a.cmd == "focus" else []
        else:
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
                db.row_factory = sqlite3.Row
                db.execute("BEGIN")
                require_supported_schema(db)
                result = run(db, a)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Ledger: {exc}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
