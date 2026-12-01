"""
Encrypted Backend Secret Vault for SMC BRAIN AI.
- Stores sensitive connection credentials exclusively on the backend.
- Uses authenticated stream encryption (HMAC-SHA256 + SHA256-CTR with random nonce + MAC).
- Never exposes plaintext secrets back to UI/Android or audit logs.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import Any

from database.db import DatabaseManager, utc_now_iso

ALLOWED_SECRET_KEYS = frozenset(
    {
        "MT5_BRIDGE_SECRET",
        "GEMINI_API_KEY",
        "WHATSAPP_ACCESS_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID",
        "WHATSAPP_VERIFY_TOKEN",
        "WHATSAPP_APP_SECRET",
        "WHATSAPP_ALLOWED_NUMBERS",
    }
)


def mask_secret_value(raw: str) -> str:
    clean = (raw or "").strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return "••••••••"
    return f"••••••••{clean[-4:]}"


class SecretVault:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self._ensure_schema()
        self._master_key = self._load_or_create_master_key()

    def _ensure_schema(self) -> None:
        self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS secure_vault (
                key TEXT PRIMARY KEY,
                ciphertext TEXT NOT NULL,
                masked_hint TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL
            )
            """
        )

    def _load_or_create_master_key(self) -> bytes:
        env_key = os.environ.get("SMC_VAULT_KEY", "").strip() or os.environ.get("SMC_SESSION_SECRET", "").strip()
        if env_key:
            return hashlib.sha256(env_key.encode("utf-8")).digest()

        key_path = self.db.db_path.parent / ".smc_vault.key"
        if key_path.exists():
            raw = key_path.read_bytes().strip()
            if len(raw) >= 32:
                return hashlib.sha256(raw).digest()

        key_bytes = secrets.token_bytes(32)
        key_path.write_bytes(key_bytes)
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            pass
        return hashlib.sha256(key_bytes).digest()

    def _keystream(self, nonce: bytes, length: int) -> bytes:
        enc_key = hmac.new(self._master_key, b"enc" + nonce, hashlib.sha256).digest()
        out = bytearray()
        counter = 0
        while len(out) < length:
            block = hashlib.sha256(enc_key + counter.to_bytes(4, "big")).digest()
            out.extend(block)
            counter += 1
        return bytes(out[:length])

    def _encrypt(self, plaintext: str) -> str:
        nonce = secrets.token_bytes(16)
        data = plaintext.encode("utf-8")
        stream = self._keystream(nonce, len(data))
        cipher = bytes(a ^ b for a, b in zip(data, stream))
        mac_key = hmac.new(self._master_key, b"mac", hashlib.sha256).digest()
        tag = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
        return base64.urlsafe_b64encode(nonce + tag + cipher).decode("ascii")

    def _decrypt(self, token: str) -> str:
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
        if len(raw) < 48:
            raise ValueError("Corrupted vault record")
        nonce = raw[:16]
        tag = raw[16:48]
        cipher = raw[48:]
        mac_key = hmac.new(self._master_key, b"mac", hashlib.sha256).digest()
        expected = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            raise ValueError("Vault authentication failed")
        stream = self._keystream(nonce, len(cipher))
        plain = bytes(a ^ b for a, b in zip(cipher, stream))
        return plain.decode("utf-8")

    def set_secret(self, name: str, value: str, actor: str) -> None:
        if name not in ALLOWED_SECRET_KEYS:
            raise ValueError(f"مفتاح غير مدعوم: {name}")
        clean = value.strip()
        if not clean:
            raise ValueError("لا يمكن حفظ قيمة فارغة.")
        encrypted = self._encrypt(clean)
        masked = mask_secret_value(clean)
        self.db.execute(
            """
            INSERT INTO secure_vault (key, ciphertext, masked_hint, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                ciphertext = excluded.ciphertext,
                masked_hint = excluded.masked_hint,
                updated_at = excluded.updated_at,
                updated_by = excluded.updated_by
            """,
            (name, encrypted, masked, utc_now_iso(), actor),
        )
        self.db.log_audit(actor, "USER", "VAULT_SECRET_SAVED", name, {"masked_hint": masked})

    def delete_secret(self, name: str, actor: str) -> bool:
        if name not in ALLOWED_SECRET_KEYS:
            raise ValueError(f"مفتاح غير مدعوم: {name}")
        deleted = self.db.execute("DELETE FROM secure_vault WHERE key = ?", (name,))
        self.db.log_audit(actor, "USER", "VAULT_SECRET_DELETED", name, {})
        return deleted > 0

    def get_secret(self, name: str) -> str:
        if name not in ALLOWED_SECRET_KEYS:
            return ""
        row = self.db.query_one("SELECT ciphertext FROM secure_vault WHERE key = ?", (name,))
        if row is not None:
            try:
                val = self._decrypt(row["ciphertext"]).strip()
                if val:
                    return val
            except Exception:
                return ""
        return os.environ.get(name, "").strip()

    def get_secret_status(self, name: str) -> dict[str, Any]:
        if name not in ALLOWED_SECRET_KEYS:
            return {"configured": False, "source": "none", "masked": ""}
        row = self.db.query_one("SELECT masked_hint, updated_at FROM secure_vault WHERE key = ?", (name,))
        if row is not None:
            return {
                "configured": True,
                "source": "vault",
                "masked": row["masked_hint"],
                "updated_at": row["updated_at"],
            }
        env_val = os.environ.get(name, "").strip()
        if env_val and env_val not in ("MY_GEMINI_API_KEY", "MY_APP_URL"):
            return {
                "configured": True,
                "source": "env",
                "masked": mask_secret_value(env_val),
                "updated_at": None,
            }
        return {"configured": False, "source": "none", "masked": "", "updated_at": None}
