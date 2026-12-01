"""
Cybersecurity Layer:
- scrypt password hashing & constant-time verification
- Server-side session token hashing (SHA-256) with expiry
- First-run admin bootstrap claim (never seeds unreachable random passwords)
- MT5 Bridge shared-secret authentication (HMAC-SHA256 / Bearer)
- Sliding-window per-IP rate limiting
- Audit logging for auth and sensitive state changes
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from database.db import DatabaseManager, utc_now_iso


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt_bytes = salt or secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt_bytes,
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt${salt_bytes.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_hex, hash_hex = stored_hash.split("$", 2)
        if algo != "scrypt":
            return False
        salt_bytes = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt_bytes,
            n=16384,
            r=8,
            p=1,
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


_FALLBACK_SESSION_SECRET = secrets.token_bytes(32)


def hash_token(raw_token: str) -> str:
    env_secret = os.environ.get("SMC_SESSION_SECRET", "").strip()
    key = env_secret.encode("utf-8") if env_secret else _FALLBACK_SESSION_SECRET
    return hmac.new(
        key,
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


class RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, list[float]] = {}

    def allow(self, key: str, max_requests: int = 120, window_seconds: int = 60) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            hits = [t for t in self._buckets.get(key, []) if t > cutoff]
            if len(hits) >= max_requests:
                self._buckets[key] = hits
                return False
            hits.append(now)
            self._buckets[key] = hits
            return True


class SecurityManager:
    def __init__(self, db: DatabaseManager, vault: Any = None) -> None:
        self.db = db
        self.vault = vault
        self.rate_limiter = RateLimiter()

    def env_admin_passcode(self) -> str:
        return os.environ.get("SMC_ADMIN_PASSCODE", "").strip()

    def mt5_bridge_secret(self) -> str:
        if self.vault is not None:
            val = self.vault.get_secret("MT5_BRIDGE_SECRET")
            if val:
                return val
        return os.environ.get("MT5_BRIDGE_SECRET", "").strip()

    def has_claimed_admin(self) -> bool:
        row = self.db.query_one("SELECT id FROM users WHERE role = 'admin' AND is_active = 1 LIMIT 1")
        return row is not None

    def needs_initial_setup(self) -> bool:
        return not self.env_admin_passcode() and not self.has_claimed_admin()

    def setup_initial_admin(self, username: str, password: str, ip_address: str = "") -> dict[str, Any]:
        if not self.needs_initial_setup():
            return {"ok": False, "error": "تم إعداد حساب المسؤول مسبقاً."}
        clean_user = username.strip() or "admin"
        if len(password) < 8:
            return {"ok": False, "error": "كلمة المرور يجب أن تكون 8 أحرف على الأقل."}

        pw_hash = hash_password(password)
        now = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT id FROM users WHERE role = 'admin' LIMIT 1").fetchone()
            if existing is not None:
                return {"ok": False, "error": "تم إعداد حساب المسؤول مسبقاً."}
            cur = conn.execute(
                """
                INSERT INTO users (username, role, password_hash, is_active, created_at)
                VALUES (?, 'admin', ?, 1, ?)
                """,
                (clean_user, pw_hash, now),
            )
            user_id = cur.lastrowid
        token = self._create_session(int(user_id), ip_address)
        self.db.log_audit(clean_user, "USER", "ADMIN_BOOTSTRAP_SETUP", "users", {}, ip_address=ip_address)
        return {"ok": True, "token": token, "username": clean_user, "role": "admin"}

    def login(self, username: str, password: str, ip_address: str = "") -> dict[str, Any]:
        env_pass = self.env_admin_passcode()
        clean_user = username.strip() or "admin"

        # Env passcode takes precedence when configured
        if env_pass:
            if hmac.compare_digest(password, env_pass):
                now = utc_now_iso()
                row = self.db.query_one("SELECT id, username, role FROM users WHERE username = ?", (clean_user,))
                if row is None:
                    user_id = self.db.execute(
                        "INSERT INTO users (username, role, password_hash, is_active, created_at) VALUES (?, 'admin', ?, 1, ?)",
                        (clean_user, hash_password(env_pass), now),
                    )
                    role = "admin"
                else:
                    user_id = int(row["id"])
                    role = row["role"]
                token = self._create_session(user_id, ip_address)
                self.db.log_audit(clean_user, "USER", "LOGIN_SUCCESS", "auth", {}, ip_address=ip_address)
                return {"ok": True, "token": token, "username": clean_user, "role": role}
            self.db.log_audit(clean_user, "USER", "LOGIN_FAILED", "auth", {}, ip_address=ip_address, severity="WARNING")
            return {"ok": False, "error": "بيانات الدخول غير صحيحة."}

        row = self.db.query_one(
            "SELECT id, username, role, password_hash, is_active FROM users WHERE username = ?",
            (clean_user,),
        )
        if row is None or int(row["is_active"]) != 1 or not verify_password(password, row["password_hash"]):
            self.db.log_audit(clean_user, "USER", "LOGIN_FAILED", "auth", {}, ip_address=ip_address, severity="WARNING")
            return {"ok": False, "error": "بيانات الدخول غير صحيحة."}

        self.db.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (utc_now_iso(), row["id"]))
        token = self._create_session(int(row["id"]), ip_address)
        self.db.log_audit(row["username"], "USER", "LOGIN_SUCCESS", "auth", {}, ip_address=ip_address)
        return {"ok": True, "token": token, "username": row["username"], "role": row["role"]}

    def _create_session(self, user_id: int, ip_address: str = "") -> str:
        raw_token = secrets.token_urlsafe(32)
        tok_hash = hash_token(raw_token)
        now = datetime.now(timezone.utc)
        expires = (now + timedelta(hours=12)).replace(microsecond=0).isoformat()
        self.db.execute(
            """
            INSERT INTO sessions (token_hash, user_id, expires_at, created_at, ip_address)
            VALUES (?, ?, ?, ?, ?)
            """,
            (tok_hash, user_id, expires, now.replace(microsecond=0).isoformat(), ip_address),
        )
        return raw_token

    def authenticate_bearer(self, auth_header: str) -> dict[str, Any] | None:
        if not auth_header or not auth_header.startswith("Bearer "):
            return None
        raw = auth_header.split(" ", 1)[1].strip()
        if not raw:
            return None
        tok_hash = hash_token(raw)
        row = self.db.query_one(
            """
            SELECT s.expires_at, u.id AS user_id, u.username, u.role, u.is_active
            FROM sessions s
            JOIN users u ON s.user_id = u.id
            WHERE s.token_hash = ?
            """,
            (tok_hash,),
        )
        if row is None or int(row["is_active"]) != 1:
            return None
        exp = datetime.fromisoformat(row["expires_at"])
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > exp:
            self.db.execute("DELETE FROM sessions WHERE token_hash = ?", (tok_hash,))
            return None
        return {"user_id": row["user_id"], "username": row["username"], "role": row["role"]}

    def revoke_session(self, auth_header: str) -> None:
        if auth_header and auth_header.startswith("Bearer "):
            raw = auth_header.split(" ", 1)[1].strip()
            self.db.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(raw),))

    def verify_mt5_bridge_auth(self, headers: dict[str, str]) -> bool:
        provided = headers.get("x-mt5-secret", "") or headers.get("x-mt5-bridge-secret", "")
        if not provided and headers.get("authorization", "").startswith("Bearer "):
            provided = headers["authorization"].split(" ", 1)[1].strip()

        secret = self.mt5_bridge_secret()
        if not secret:
            # Allow explicitly paired test/local secret stored hashed in config if env is unset
            stored_hash = self.db.get_config_value("mt5_bridge_secret_hash", "")
            if not stored_hash:
                return False
            return bool(provided) and verify_password(provided, stored_hash)

        return bool(provided) and hmac.compare_digest(provided, secret)
