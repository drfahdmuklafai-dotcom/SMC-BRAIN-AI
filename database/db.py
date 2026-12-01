"""
Thread-safe SQLite database layer with parameterized queries, WAL journaling,
safe backups, and persistent risk/halt state initialization.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

DEFAULT_SYSTEM_CONFIG: dict[str, Any] = {
    "trading_mode": "MANUAL",  # MANUAL | AUTO_EXECUTION | AUTO_SIGNALS_WITH_APPROVAL
    "live_trading_enabled": False,  # Mandatory Rule: NEVER auto-enable live trading on install
    "paper_test_mode": True,  # Mandatory Rule: Test mode strictly separated from live trading
    "trade_mode": "SINGLE",  # SINGLE | MULTIPLE
    "max_open_trades": 1,  # 1 when SINGLE, or 2 | 3 | 5 | 10 when MULTIPLE
    "monitored_pairs": ["EURUSD", "GBPUSD", "XAUUSD"],
    "analysis_timeframes": ["M15", "H1", "H4"],
    "risk_preset": "5",  # 1 | 2 | 5 | 10 | CUSTOM
    "risk_amount_usd": 5.0,
    "multipliers_enabled": False,
    "multiplier_factor": 2.0,  # 1.5 | 2.0 | 3.0
    "max_multiplier_steps": 3,
    "max_trade_amount_usd": 25.0,
    "max_consecutive_losses": 3,
    "max_total_exposure_usd": 50.0,
    "daily_loss_limit_usd": 20.0,  # 10 | 20 | 50 | 100 | CUSTOM
    "daily_loss_action": "HALT_NEW_ONLY",  # HALT_NEW_ONLY | HALT_AND_CLOSE_SYSTEM
    "broker_utc_offset_hours": 2,
    "signal_ttl_seconds": 900,
    "min_signal_score": 65,
    "max_spread_points": 35,
    "max_slippage_points": 20,
    "whatsapp_notifications_enabled": True,
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def broker_day_start_iso(utc_offset_hours: int = 2, now_utc: datetime | None = None) -> str:
    current = now_utc or datetime.now(timezone.utc)
    offset_seconds = utc_offset_hours * 3600
    broker_ts = current.timestamp() + offset_seconds
    broker_dt = datetime.fromtimestamp(broker_ts, tz=timezone.utc)
    broker_midnight = datetime(
        broker_dt.year, broker_dt.month, broker_dt.day, 0, 0, 0, tzinfo=timezone.utc
    )
    utc_midnight = datetime.fromtimestamp(
        broker_midnight.timestamp() - offset_seconds, tz=timezone.utc
    )
    return utc_midnight.replace(microsecond=0).isoformat()


class DatabaseManager:
    """Thread-safe parameterized SQLite database wrapper."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        resolved = db_path or os.environ.get("SMC_DB_PATH", "database/smc_brain.db")
        self.db_path = Path(resolved)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._connect()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self.transaction() as conn:
            cur = conn.execute(sql, params)
            return cur.lastrowid or cur.rowcount

    def query_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(sql, params).fetchone()
                return dict(row) if row is not None else None
            finally:
                conn.close()

    def query_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def _initialize(self) -> None:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(schema_sql)
                now = utc_now_iso()
                for key, val in DEFAULT_SYSTEM_CONFIG.items():
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO system_config (key, value_json, updated_at, updated_by)
                        VALUES (?, ?, ?, ?)
                        """,
                        (key, json.dumps(val), now, "system_bootstrap"),
                    )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO daily_protection_state (
                        id, is_halted, halt_reason, broker_day_start
                    ) VALUES (1, 0, '', ?)
                    """,
                    (broker_day_start_iso(DEFAULT_SYSTEM_CONFIG["broker_utc_offset_hours"]),),
                )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO mt5_bridge_state (id, connected)
                    VALUES (1, 0)
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def get_all_config(self) -> dict[str, Any]:
        rows = self.query_all("SELECT key, value_json FROM system_config")
        config = dict(DEFAULT_SYSTEM_CONFIG)
        for row in rows:
            config[row["key"]] = json.loads(row["value_json"])
        return config

    def get_config_value(self, key: str, default: Any = None) -> Any:
        row = self.query_one("SELECT value_json FROM system_config WHERE key = ?", (key,))
        if row is None:
            return default
        return json.loads(row["value_json"])

    def set_config_value(self, key: str, value: Any, updated_by: str) -> None:
        now = utc_now_iso()
        self.execute(
            """
            INSERT INTO system_config (key, value_json, updated_at, updated_by)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value_json = excluded.value_json,
                updated_at = excluded.updated_at,
                updated_by = excluded.updated_by
            """,
            (key, json.dumps(value), now, updated_by),
        )

    def log_audit(
        self,
        actor: str,
        actor_type: str,
        action: str,
        resource: str,
        details: dict[str, Any],
        ip_address: str = "",
        severity: str = "INFO",
    ) -> None:
        self.execute(
            """
            INSERT INTO audit_logs (
                actor, actor_type, action, resource, details_json, ip_address, severity, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor,
                actor_type,
                action,
                resource,
                json.dumps(details, ensure_ascii=False),
                ip_address,
                severity,
                utc_now_iso(),
            ),
        )

    def backup_database(self, backup_dir: str | Path | None = None) -> Path:
        target_dir = Path(
            backup_dir or os.environ.get("SMC_BACKUP_DIR", "database/backups")
        )
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest = target_dir / f"smc_brain_{stamp}.db"
        with self._lock:
            src = self._connect()
            try:
                dst = sqlite3.connect(str(dest))
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()
        return dest
