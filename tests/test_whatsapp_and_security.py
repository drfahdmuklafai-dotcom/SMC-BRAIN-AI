import hashlib
import hmac
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.core import SMCBrainApplication
from smc_engine.models import Direction, SMCSignal


class TestWhatsAppAndSecurity(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "test_sec.db")
        os.environ["WHATSAPP_APP_SECRET"] = "wa_test_app_secret_987654"
        os.environ["WHATSAPP_VERIFY_TOKEN"] = "wa_verify_token_abc"
        os.environ["WHATSAPP_ALLOWED_NUMBERS"] = "966500000001"
        self.app = SMCBrainApplication(db_path=self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _sign(self, body: bytes) -> str:
        digest = hmac.new(
            os.environ["WHATSAPP_APP_SECRET"].encode("utf-8"),
            body,
            hashlib.sha256,
        ).hexdigest()
        return f"sha256={digest}"

    def _wa_payload(self, msg_id: str, sender: str, text: str) -> bytes:
        return json.dumps(
            {
                "entry": [
                    {
                        "changes": [
                            {
                                "value": {
                                    "messages": [
                                        {
                                            "id": msg_id,
                                            "from": sender,
                                            "text": {"body": text},
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                ]
            }
        ).encode("utf-8")

    def test_auth_bootstrap_sqli_and_unauthenticated_rejection(self) -> None:
        # Unauthenticated dashboard blocked
        st, _ = self.app.handle_request("GET", "/api/dashboard", headers={})
        self.assertEqual(st, 401)

        # First-run setup creates admin and locks setup
        st, res = self.app.handle_request(
            "POST",
            "/api/auth/setup",
            headers={},
            raw_body=json.dumps({"username": "admin", "password": "StrongPassword123!"}).encode(),
        )
        self.assertEqual(st, 200)
        token = res["token"]

        # Second setup attempt rejected
        st2, _ = self.app.handle_request(
            "POST",
            "/api/auth/setup",
            headers={},
            raw_body=json.dumps({"username": "hacker", "password": "StrongPassword123!"}).encode(),
        )
        self.assertEqual(st2, 400)

        # SQL injection in login username fails cleanly
        st_sqli, _ = self.app.handle_request(
            "POST",
            "/api/auth/login",
            headers={},
            raw_body=json.dumps({"username": "admin' OR '1'='1", "password": "wrong"}).encode(),
        )
        self.assertEqual(st_sqli, 401)

        # Authenticated dashboard succeeds & live_trading_enabled defaults to False
        st_dash, dash = self.app.handle_request(
            "GET",
            "/api/dashboard",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(st_dash, 200)
        self.assertFalse(dash["config"]["live_trading_enabled"])

    def test_whatsapp_signature_auth_replay_and_signal_expiry(self) -> None:
        # Invalid signature -> 403
        raw = self._wa_payload("wamid.1", "966500000001", "STATUS")
        st_bad, _ = self.app.handle_request(
            "POST", "/api/whatsapp/webhook", headers={"X-Hub-Signature-256": "sha256=deadbeef"}, raw_body=raw
        )
        self.assertEqual(st_bad, 403)

        # Unauthorized sender -> ignored & logged
        raw_unauth = self._wa_payload("wamid.2", "966599999999", "START")
        st_u, body_u = self.app.handle_request(
            "POST",
            "/api/whatsapp/webhook",
            headers={"X-Hub-Signature-256": self._sign(raw_unauth)},
            raw_body=raw_unauth,
        )
        self.assertEqual(st_u, 200)
        self.assertEqual(body_u["processed"][0]["status"], "UNAUTHORIZED")

        # Create valid signal and approve via WhatsApp
        sig = SMCSignal(
            signal_id="SIG-WA-001",
            symbol="EURUSD",
            timeframe="M15",
            htf_timeframe="H1",
            direction=Direction.BUY,
            entry_price=1.08500,
            stop_loss=1.08250,
            take_profit=1.09000,
            sl_pips=25.0,
            risk_reward=2.0,
            score=82,
            reason_summary="BOS + Sweep + OB",
            concepts={},
            mtf_alignment={},
        )
        self.app.executor.save_signal(sig)

        raw_ok = self._wa_payload("wamid.3", "966500000001", "APPROVE SIG-WA-001")
        st_ok, body_ok = self.app.handle_request(
            "POST",
            "/api/whatsapp/webhook",
            headers={"X-Hub-Signature-256": self._sign(raw_ok)},
            raw_body=raw_ok,
        )
        self.assertEqual(st_ok, 200)
        self.assertTrue(body_ok["processed"][0]["result"]["ok"])

        # Replay exact same message ID -> DUPLICATE_IGNORED
        st_rep, body_rep = self.app.handle_request(
            "POST",
            "/api/whatsapp/webhook",
            headers={"X-Hub-Signature-256": self._sign(raw_ok)},
            raw_body=raw_ok,
        )
        self.assertEqual(st_rep, 200)
        self.assertEqual(body_rep["processed"][0]["status"], "DUPLICATE_IGNORED")

        # Expired signal approval MUST be rejected
        expired_sig = SMCSignal(
            signal_id="SIG-EXP-002",
            symbol="GBPUSD",
            timeframe="M15",
            htf_timeframe="H1",
            direction=Direction.SELL,
            entry_price=1.26500,
            stop_loss=1.26750,
            take_profit=1.26000,
            sl_pips=25.0,
            risk_reward=2.0,
            score=80,
            reason_summary="CHoCH + FVG",
            concepts={},
            mtf_alignment={},
        )
        self.app.executor.save_signal(expired_sig)
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        self.app.db.execute("UPDATE smc_signals SET expires_at = ? WHERE signal_id = ?", (past, "SIG-EXP-002"))

        raw_exp = self._wa_payload("wamid.4", "966500000001", "APPROVE SIG-EXP-002")
        _, body_exp = self.app.handle_request(
            "POST",
            "/api/whatsapp/webhook",
            headers={"X-Hub-Signature-256": self._sign(raw_exp)},
            raw_body=raw_exp,
        )
        self.assertFalse(body_exp["processed"][0]["result"]["ok"])

    def test_learning_engine_insufficient_data_guard(self) -> None:
        report = self.app.learning.generate_report(include_test_mode=True)
        self.assertFalse(report["data_sufficient"])
        self.assertFalse(report["auto_risk_modification_allowed"])

    def test_empty_env_defaults_and_startup_safety(self) -> None:
        from backend.security import _FALLBACK_SESSION_SECRET

        saved_env = {
            k: os.environ.pop(k, None)
            for k in (
                "SMC_SESSION_SECRET",
                "SMC_ADMIN_PASSCODE",
                "MT5_BRIDGE_SECRET",
                "WHATSAPP_ACCESS_TOKEN",
                "WHATSAPP_PHONE_NUMBER_ID",
                "WHATSAPP_VERIFY_TOKEN",
                "WHATSAPP_APP_SECRET",
                "WHATSAPP_ALLOWED_NUMBERS",
                "SMC_DB_PATH",
                "SMC_BACKUP_DIR",
            )
        }
        try:
            db_file = Path(self.tmp.name) / "custom_db" / "smc_brain.db"
            backup_dir = Path(self.tmp.name) / "custom_backups"
            os.environ["SMC_DB_PATH"] = str(db_file)
            os.environ["SMC_BACKUP_DIR"] = str(backup_dir)

            self.assertEqual(len(_FALLBACK_SESSION_SECRET), 32)
            fresh_app = SMCBrainApplication()

            # 1. Needs first-run admin setup
            st, auth_st = fresh_app.handle_request("GET", "/api/auth/status", headers={})
            self.assertEqual(st, 200)
            self.assertTrue(auth_st["needs_setup"])

            # 2. Setup admin & verify session works with empty SMC_SESSION_SECRET
            st, setup_res = fresh_app.handle_request(
                "POST",
                "/api/auth/setup",
                headers={},
                raw_body=json.dumps({"username": "admin", "password": "MyStrongPassword!1"}).encode(),
            )
            self.assertEqual(st, 200)
            token = setup_res["token"]

            st, dash = fresh_app.handle_request(
                "GET", "/api/dashboard", headers={"Authorization": f"Bearer {token}"}
            )
            self.assertEqual(st, 200)
            self.assertEqual(dash["config"]["trading_mode"], "MANUAL")
            self.assertTrue(dash["config"]["paper_test_mode"])
            self.assertFalse(dash["config"]["live_trading_enabled"])
            self.assertFalse(dash["mt5_bridge"]["connected"])
            self.assertFalse(dash["whatsapp_configured"])

            # 3. Missing MT5_BRIDGE_SECRET rejects ALL bridge requests (empty or arbitrary secret)
            st_m1, _ = fresh_app.handle_request("POST", "/api/mt5-bridge/heartbeat", headers={})
            st_m2, _ = fresh_app.handle_request(
                "POST",
                "/api/mt5-bridge/heartbeat",
                headers={"X-MT5-Secret": "anything-at-all-123456"},
            )
            self.assertEqual(st_m1, 401)
            self.assertEqual(st_m2, 401)

            # 4. Missing WhatsApp keys do not crash status/webhook/broadcast
            st_wa_st, wa_st = fresh_app.handle_request(
                "GET", "/api/whatsapp/status", headers={"Authorization": f"Bearer {token}"}
            )
            self.assertEqual(st_wa_st, 200)
            self.assertFalse(wa_st["configured"])
            st_wa_hook, _ = fresh_app.handle_request("POST", "/api/whatsapp/webhook", headers={}, raw_body=b"{}")
            self.assertEqual(st_wa_hook, 403)
            self.assertEqual(fresh_app.whatsapp.broadcast_alert("test"), [])

            # 5. Database & Backup paths work cleanly
            st_bak, bak_res = fresh_app.handle_request(
                "POST", "/api/security/backup", headers={"Authorization": f"Bearer {token}"}
            )
            self.assertEqual(st_bak, 200)
            self.assertTrue((backup_dir / bak_res["backup_file"]).exists())
            self.assertTrue(db_file.exists())

            # 6. Live trading cannot be enabled without explicit confirmation
            st_live, _ = fresh_app.handle_request(
                "PUT",
                "/api/config",
                headers={"Authorization": f"Bearer {token}"},
                raw_body=json.dumps({"live_trading_enabled": True}).encode(),
            )
            self.assertEqual(st_live, 400)
        finally:
            for k, v in saved_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
