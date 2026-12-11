"""Read/write connector settings. Tokens are encrypted; the API only ever returns a masked hint."""
from datetime import datetime

from ..db import DB, iso, j, unj
from . import secrets
from .config_models import APIFY_DEFAULT_ACTORS, APIFY_DEFAULT_INPUT, LABELS, MODELS

KINDS = tuple(MODELS)


def load(db: DB, kind: str) -> tuple[object, str | None, dict | None]:
    """-> (validated config model, decrypted token or None, raw row or None). For server-side use only."""
    row = db.one("SELECT * FROM connector_configs WHERE kind=%s", (kind,))
    cfg = MODELS[kind](**(unj(row["config"]) or {})) if row else MODELS[kind]()
    return cfg, secrets.decrypt(row["secret_enc"]) if row else None, row


def save(db: DB, kind: str, cfg, enabled: bool, secret: str | None, clear_secret: bool) -> None:
    """secret=None keeps the stored token; clear_secret removes it."""
    cur = db.one("SELECT secret_enc, secret_hint FROM connector_configs WHERE kind=%s", (kind,))
    enc, hint = (cur["secret_enc"], cur["secret_hint"]) if cur else (None, None)
    if clear_secret:
        enc, hint = None, None
    if secret:
        secret = secret.strip()
        enc, hint = secrets.encrypt(secret), secrets.hint(secret)
    db.run("INSERT INTO connector_configs (kind, enabled, config, secret_enc, secret_hint) VALUES (%s,%s,%s,%s,%s) "
           "ON DUPLICATE KEY UPDATE enabled=VALUES(enabled), config=VALUES(config), secret_enc=VALUES(secret_enc), "
           "secret_hint=VALUES(secret_hint)", (kind, int(enabled), j(cfg.model_dump()), enc, hint))
    db.commit()


def record_test(db: DB, kind: str, ok: bool, msg: str, detail: dict | None) -> None:
    db.run("UPDATE connector_configs SET last_test_at=%s, last_test_ok=%s, last_test_msg=%s, last_test_detail=%s WHERE kind=%s",
           (datetime.utcnow(), int(ok), msg[:1000], j(detail), kind))
    db.commit()


def record_run(db: DB, kind: str, batch_id: int) -> None:
    db.run("UPDATE connector_configs SET last_run_at=%s, last_batch_id=%s WHERE kind=%s", (datetime.utcnow(), batch_id, kind))


def public(db: DB, kind: str) -> dict:
    cfg, _, row = load(db, kind)
    data = cfg.model_dump()
    out = {"kind": kind, "label": LABELS[kind], "configured": bool(row and row["secret_enc"] and _has_targets(kind, cfg)),
           "has_secret": bool(row and row["secret_enc"]), "secret_hint": row["secret_hint"] if row else None,
           "enabled": bool(row["enabled"]) if row else False, "config": data,
           "last_test": None, "last_run_at": iso(row["last_run_at"]) if row else None,
           "last_batch_id": row["last_batch_id"] if row else None}
    if row and row["last_test_at"]:
        out["last_test"] = {"at": iso(row["last_test_at"]), "ok": bool(row["last_test_ok"]), "message": row["last_test_msg"],
                            "detail": unj(row["last_test_detail"])}
    if kind == "apify":
        from .apify import DEFAULT_MAPS
        out["config"]["input"] = data["input"] if data["input"] is not None else APIFY_DEFAULT_INPUT[data["platform"]]
        out["defaults"] = {"actors": APIFY_DEFAULT_ACTORS, "inputs": APIFY_DEFAULT_INPUT, "field_maps": DEFAULT_MAPS}
    return out


def _has_targets(kind: str, cfg) -> bool:
    return bool(cfg.targets or cfg.hashtags) if kind == "apify" else bool(cfg.fb_page_ids or cfg.ig_user_ids)
