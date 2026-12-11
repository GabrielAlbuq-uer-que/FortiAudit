from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "fortiaudit.db"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def get_conn():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                logo_b64 TEXT NOT NULL DEFAULT '',
                default_footer TEXT NOT NULL DEFAULT '© Copyright: FortiAudit',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                hostname TEXT NOT NULL DEFAULT '',
                model TEXT NOT NULL DEFAULT '',
                serial TEXT NOT NULL DEFAULT '',
                firmware TEXT NOT NULL DEFAULT '',
                source_type TEXT NOT NULL DEFAULT 'conf',
                source_label TEXT NOT NULL DEFAULT '',
                raw_cli TEXT NOT NULL DEFAULT '',
                raw_parsed_json TEXT NOT NULL,
                raw_audit_json TEXT NOT NULL,
                api_meta_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS audit_overrides (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER NOT NULL,
                scope TEXT NOT NULL,
                item_key TEXT NOT NULL,
                patch_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (audit_id) REFERENCES audits(id) ON DELETE CASCADE,
                UNIQUE(audit_id, scope, item_key)
            );

            CREATE INDEX IF NOT EXISTS idx_audits_client_id ON audits(client_id);
            CREATE INDEX IF NOT EXISTS idx_overrides_audit_id ON audit_overrides(audit_id);
            """
        )


# ==============================================================================
# CLIENTS CRUD
# ==============================================================================
def list_clients() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT c.*,
                   COUNT(a.id) AS audits_count,
                   MAX(a.created_at) AS last_audit_at
            FROM clients c
            LEFT JOIN audits a ON a.client_id = c.id
            GROUP BY c.id
            ORDER BY COALESCE(MAX(a.created_at), c.updated_at) DESC, c.id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def get_client(client_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
        return dict(row) if row else None


def find_client_by_name(name: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM clients WHERE LOWER(TRIM(name)) = LOWER(TRIM(?)) LIMIT 1",
            (name,),
        ).fetchone()
        return dict(row) if row else None


def create_client(
    name: str,
    logo_b64: str = "",
    default_footer: str = "© Copyright: FortiAudit",
    notes: str = "",
) -> dict[str, Any]:
    now = _now_iso()
    clean_name = name.strip() or "Matriz"
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO clients (name, logo_b64, default_footer, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (clean_name, logo_b64 or "", default_footer or "© Copyright: FortiAudit", notes or "", now, now),
        )
        cid = cur.lastrowid
        row = conn.execute("SELECT * FROM clients WHERE id = ?", (cid,)).fetchone()
        return dict(row)


def update_client(client_id: int, fields: dict[str, Any]) -> dict[str, Any] | None:
    allowed = {"name", "logo_b64", "default_footer", "notes"}
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not updates:
        return get_client(client_id)
    updates["updated_at"] = _now_iso()
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    params = list(updates.values()) + [client_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE clients SET {set_clause} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
        return dict(row) if row else None


def delete_client(client_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))
        return cur.rowcount > 0


# ==============================================================================
# AUDITS CRUD
# ==============================================================================
def create_audit(
    client_id: int,
    hostname: str,
    model: str,
    serial: str,
    firmware: str,
    source_type: str,
    source_label: str,
    raw_cli: str,
    raw_parsed: dict[str, Any],
    raw_audit: dict[str, Any],
    api_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO audits (
                client_id, hostname, model, serial, firmware,
                source_type, source_label, raw_cli,
                raw_parsed_json, raw_audit_json, api_meta_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                client_id,
                hostname,
                model,
                serial,
                firmware,
                source_type,
                source_label,
                raw_cli,
                json.dumps(raw_parsed, ensure_ascii=False),
                json.dumps(raw_audit, ensure_ascii=False),
                json.dumps(api_meta or {}, ensure_ascii=False),
                now,
            ),
        )
        aid = cur.lastrowid
        conn.execute("UPDATE clients SET updated_at = ? WHERE id = ?", (now, client_id))
        row = conn.execute("SELECT * FROM audits WHERE id = ?", (aid,)).fetchone()
        return dict(row)


def get_audit(audit_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
        return dict(row) if row else None


def list_audits(client_id: int | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if client_id is not None:
            rows = conn.execute(
                """
                SELECT a.id, a.client_id, c.name AS client_name,
                       a.hostname, a.model, a.serial, a.firmware,
                       a.source_type, a.source_label, a.raw_audit_json, a.created_at,
                       (SELECT COUNT(*) FROM audit_overrides o WHERE o.audit_id = a.id) AS overrides_count
                FROM audits a
                JOIN clients c ON c.id = a.client_id
                WHERE a.client_id = ?
                ORDER BY a.created_at DESC, a.id DESC
                """,
                (client_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.id, a.client_id, c.name AS client_name,
                       a.hostname, a.model, a.serial, a.firmware,
                       a.source_type, a.source_label, a.raw_audit_json, a.created_at,
                       (SELECT COUNT(*) FROM audit_overrides o WHERE o.audit_id = a.id) AS overrides_count
                FROM audits a
                JOIN clients c ON c.id = a.client_id
                ORDER BY a.created_at DESC, a.id DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]


def delete_audit(audit_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM audits WHERE id = ?", (audit_id,))
        return cur.rowcount > 0


# ==============================================================================
# OVERRIDES CRUD
# ==============================================================================
def list_overrides(audit_id: int, scope: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if scope:
            rows = conn.execute(
                "SELECT * FROM audit_overrides WHERE audit_id = ? AND scope = ? ORDER BY id ASC",
                (audit_id, scope),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_overrides WHERE audit_id = ? ORDER BY id ASC",
                (audit_id,),
            ).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            item["patch"] = json.loads(item["patch_json"])
            result.append(item)
        return result


def get_override(audit_id: int, scope: str, item_key: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM audit_overrides WHERE audit_id = ? AND scope = ? AND item_key = ?",
            (audit_id, scope, str(item_key)),
        ).fetchone()
        if not row:
            return None
        item = dict(row)
        item["patch"] = json.loads(item["patch_json"])
        return item


def upsert_override(
    audit_id: int,
    scope: str,
    item_key: str,
    patch: dict[str, Any],
    merge: bool = True,
) -> dict[str, Any]:
    now = _now_iso()
    key = str(item_key)
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT patch_json FROM audit_overrides WHERE audit_id = ? AND scope = ? AND item_key = ?",
            (audit_id, scope, key),
        ).fetchone()
        if existing and merge:
            merged = json.loads(existing["patch_json"])
            merged.update(patch)
            final_patch = merged
        else:
            final_patch = dict(patch)

        patch_str = json.dumps(final_patch, ensure_ascii=False)
        conn.execute(
            """
            INSERT INTO audit_overrides (audit_id, scope, item_key, patch_json, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(audit_id, scope, item_key)
            DO UPDATE SET patch_json = excluded.patch_json, updated_at = excluded.updated_at
            """,
            (audit_id, scope, key, patch_str, now),
        )
        row = conn.execute(
            "SELECT * FROM audit_overrides WHERE audit_id = ? AND scope = ? AND item_key = ?",
            (audit_id, scope, key),
        ).fetchone()
        out = dict(row)
        out["patch"] = final_patch
        return out


def delete_override(audit_id: int, scope: str, item_key: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM audit_overrides WHERE audit_id = ? AND scope = ? AND item_key = ?",
            (audit_id, scope, str(item_key)),
        )
        return cur.rowcount > 0
