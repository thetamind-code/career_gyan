"""Tiny SQL migration runner: applies migrations/*.sql in order, once each. `python -m app.migrate`."""
from pathlib import Path

from .config import ROOT
from .db import db_session

MIGRATIONS = ROOT / "migrations"


def split_sql(script: str) -> list[str]:
    """Split on `;`, ignoring `--` comments and quoted strings."""
    out: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(script):
        ch = script[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"', "`"):
            quote = ch
            buf.append(ch)
        elif ch == "-" and script[i:i + 2] == "--":
            while i < len(script) and script[i] != "\n":
                i += 1
            continue
        elif ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                out.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out


def apply(directory: Path = MIGRATIONS) -> list[str]:
    applied: list[str] = []
    with db_session() as db:
        db.run("CREATE TABLE IF NOT EXISTS schema_migrations (version VARCHAR(100) PRIMARY KEY, "
               "applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB")
        done = set(db.col("SELECT version FROM schema_migrations"))
        for f in sorted(directory.glob("*.sql")):
            if f.name in done:
                continue
            for stmt in split_sql(f.read_text(encoding="utf-8")):
                db.run(stmt)  # DDL auto-commits in MySQL, so a failure stops here and the file is retried next run
            db.run("INSERT INTO schema_migrations (version) VALUES (%s)", (f.name,))
            db.commit()
            applied.append(f.name)
    return applied


if __name__ == "__main__":
    print("applied:", apply() or "nothing to do")
