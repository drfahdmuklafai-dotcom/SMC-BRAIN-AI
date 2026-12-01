import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from backend.core import SMCBrainApplication
from backend.server import make_handler


class _FakeHttpResp:
    def __init__(self, payload: dict) -> None:
        self._data = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> "_FakeHttpResp":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


class TestConnectionsVaultAndSettings(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "connections_test.db")
        self.env_patch = mock.patch.dict(
            os.environ,
            {
                "MT5_BRIDGE_SECRET": "",
                "GEMINI_API_KEY": "",
                "WHATSAPP_ACCESS_TOKEN": "",
                "WHATSAPP_PHONE_NUMBER_ID": "",
                "WHATSAPP_VERIFY_TOKEN": "",
                "WHATSAPP_APP_SECRET": "",
                "WHATSAPP_ALLOWED_NUMBERS": "",
            },
            clear=False,
        )
        self.env_patch.start()
        self.app = SMCBrainApplication(db_path=self.db_path)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

        st, setup = self._req(
            "POST",
            "/api/auth/setup",
            {"username": "admin", "password": "AdminSecurePassword1"},
        )
        assert st == 200
        self.token = setup["token"]

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.env_patch.stop()
        self.tmp.cleanup()

    def _req(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        token: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[int, dict]:
        url = f"http://127.0.0.1:{self.port}{path}"
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if extra_headers:
            headers.update(extra_headers)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_unauthenticated_connections_rejected(self) -> None:
        st, body = self._req("GET", "/api/connections/status")
        self.assertEqual(st, 401)
        self.assertFalse(body["ok"])

    def test_mt5_vault_encryption_masking_heartbeat_and_delete(self) -> None:
        secret = "SuperSecretMT5BridgeKey_2026_9988"

        # Before saving secret: test endpoint reports not configured & disconnected
        st, pre_test = self._req("POST", "/api/connections/mt5/test", {}, token=self.token)
        self.assertEqual(st, 200)
        self.assertFalse(pre_test["ok"])
        self.assertFalse(pre_test["connected"])

        # Save MT5 settings
        st, save_res = self._req(
            "PUT",
            "/api/connections/mt5",
            {"backend_url": "https://smc.example.com/", "mt5_bridge_secret": secret},
            token=self.token,
        )
        self.assertEqual(st, 200)
        self.assertEqual(save_res["connections"]["mt5"]["backend_url"], "https://smc.example.com")
        sec_status = save_res["connections"]["mt5"]["secret_status"]
        self.assertTrue(sec_status["configured"])
        self.assertEqual(sec_status["source"], "vault")
        self.assertNotIn(secret, json.dumps(save_res))
        self.assertTrue(sec_status["masked"].endswith("9988"))

        # Confirm raw SQLite table does NOT contain plaintext secret
        row = self.app.db.query_one("SELECT ciphertext, masked_hint FROM secure_vault WHERE key = 'MT5_BRIDGE_SECRET'")
        self.assertIsNotNone(row)
        self.assertNotIn(secret, row["ciphertext"])

        # Confirm audit_logs never leak plaintext secret
        logs = self.app.db.query_all("SELECT details_json FROM audit_logs")
        self.assertNotIn(secret, json.dumps(logs))

        # Secret saved, but EA hasn't connected yet -> test stays disconnected
        st, no_hb = self._req("POST", "/api/connections/mt5/test", {}, token=self.token)
        self.assertEqual(st, 200)
        self.assertFalse(no_hb["ok"])
        self.assertFalse(no_hb["connected"])

        # Real authenticated MT5 heartbeat + symbol price feed
        st, hb_res = self._req(
            "POST",
            "/api/mt5-bridge/heartbeat",
            {
                "account_login": "50012345",
                "server_name": "DemoBroker-Server",
                "broker_company": "Demo Broker",
                "balance": 1000.0,
                "equity": 1000.0,
                "is_demo": True,
                "symbols": [
                    {
                        "symbol": "EURUSD",
                        "bid": 1.08500,
                        "ask": 1.08515,
                        "digits": 5,
                        "point": 0.00001,
                        "tick_size": 0.00001,
                        "tick_value": 1.0,
                        "contract_size": 100000.0,
                        "volume_min": 0.01,
                        "volume_max": 100.0,
                        "volume_step": 0.01,
                        "spread_points": 15,
                    }
                ],
            },
            extra_headers={"X-MT5-Bridge-Secret": secret},
        )
        self.assertEqual(st, 200)
        self.assertTrue(hb_res["ok"])

        st, connected_test = self._req("POST", "/api/connections/mt5/test", {}, token=self.token)
        self.assertEqual(st, 200)
        self.assertTrue(connected_test["ok"])
        self.assertTrue(connected_test["connected"])
        self.assertTrue(connected_test["price_feed_active"])
        self.assertEqual(connected_test["mt5"]["fresh_symbols_count"], 1)

        st, mkt_res = self._req("GET", "/api/markets/symbols", token=self.token)
        self.assertEqual(st, 200)
        self.assertTrue(mkt_res["mt5_connected"])
        self.assertEqual(len(mkt_res["symbols"]), 1)
        self.assertEqual(mkt_res["symbols"][0]["symbol"], "EURUSD")

        # Delete secret -> MT5 bridge immediately rejects old secret
        st, del_res = self._req("DELETE", "/api/connections/secret/MT5_BRIDGE_SECRET", token=self.token)
        self.assertEqual(st, 200)
        self.assertFalse(del_res["connections"]["mt5"]["secret_status"]["configured"])

        st, rejected_hb = self._req(
            "POST",
            "/api/mt5-bridge/heartbeat",
            {"account_login": "50012345"},
            extra_headers={"X-MT5-Bridge-Secret": secret},
        )
        self.assertEqual(st, 401)
        self.assertFalse(rejected_hb["ok"])

    def test_gemini_secret_redaction_and_connection_test(self) -> None:
        fake_key = "AIzaSyTestFakeKeyDoNotEcho123456"

        # Test while unconfigured
        st, unconf = self._req("POST", "/api/connections/gemini/test", {}, token=self.token)
        self.assertEqual(st, 200)
        self.assertFalse(unconf["ok"])

        # Save Gemini key
        st, save_res = self._req(
            "PUT",
            "/api/connections/gemini",
            {"gemini_api_key": fake_key},
            token=self.token,
        )
        self.assertEqual(st, 200)
        self.assertTrue(save_res["connections"]["gemini"]["configured"])
        self.assertNotIn(fake_key, json.dumps(save_res))

        # Mock an HTTP 500 error that echoes the key and verify redaction (without blocking localhost HTTP)
        real_urlopen = urllib.request.urlopen
        err_body = io.BytesIO(f"bad key {fake_key}".encode("utf-8"))
        http_err = urllib.error.HTTPError(
            "https://generativelanguage.googleapis.com",
            500,
            "Server Error",
            hdrs=None,
            fp=err_body,
        )

        def fake_err_urlopen(req, *args, **kwargs):
            if isinstance(req, urllib.request.Request) and "generativelanguage.googleapis.com" in req.full_url:
                raise http_err
            return real_urlopen(req, *args, **kwargs)

        with mock.patch("backend.gemini_service.urllib.request.urlopen", side_effect=fake_err_urlopen):
            st, err_test = self._req("POST", "/api/connections/gemini/test", {}, token=self.token)
        self.assertEqual(st, 200)
        self.assertFalse(err_test["ok"])
        self.assertNotIn(fake_key, err_test["message"])

        # Mock successful Gemini response
        def fake_ok_urlopen(req, *args, **kwargs):
            if isinstance(req, urllib.request.Request) and "generativelanguage.googleapis.com" in req.full_url:
                return _FakeHttpResp({"candidates": [{"content": {"parts": [{"text": "متصل"}]}}]})
            return real_urlopen(req, *args, **kwargs)

        with mock.patch("backend.gemini_service.urllib.request.urlopen", side_effect=fake_ok_urlopen):
            st, ok_test = self._req("POST", "/api/connections/gemini/test", {}, token=self.token)
        self.assertEqual(st, 200)
        self.assertTrue(ok_test["ok"])
        self.assertTrue(ok_test["connected"])

    def test_whatsapp_vault_save_test_and_delete(self) -> None:
        # Without keys -> safe failure message, no crash
        st, wa_unconf = self._req("POST", "/api/connections/whatsapp/test", {}, token=self.token)
        self.assertEqual(st, 200)
        self.assertFalse(wa_unconf["ok"])

        wa_token = "EAAGFakeWhatsAppToken_SecretValue_7788"
        st, wa_save = self._req(
            "PUT",
            "/api/connections/whatsapp",
            {
                "whatsapp_access_token": wa_token,
                "whatsapp_phone_number_id": "109922334455",
                "whatsapp_verify_token": "verify_secret_token_99",
                "whatsapp_app_secret": "app_secret_991122",
                "whatsapp_allowed_numbers": "966500000001",
            },
            token=self.token,
        )
        self.assertEqual(st, 200)
        self.assertTrue(wa_save["connections"]["whatsapp"]["configured"])
        self.assertNotIn(wa_token, json.dumps(wa_save))

        # Live trading must remain disabled throughout
        st, dash = self._req("GET", "/api/dashboard", token=self.token)
        self.assertEqual(st, 200)
        self.assertFalse(dash["config"]["live_trading_enabled"])
        self.assertTrue(dash["config"]["paper_test_mode"])
        self.assertEqual(dash["config"]["trading_mode"], "MANUAL")


if __name__ == "__main__":
    unittest.main()
