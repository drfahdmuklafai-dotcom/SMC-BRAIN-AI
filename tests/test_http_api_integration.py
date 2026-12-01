import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend.core import SMCBrainApplication
from backend.server import make_handler


class TestHttpApiIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "http_e2e.db")
        self.app = SMCBrainApplication(db_path=self.db_path)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, dict]:
        url = f"http://127.0.0.1:{self.port}{path}"
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_full_http_lifecycle(self) -> None:
        st, health = self._req("GET", "/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(health["ok"])

        # Setup admin
        st, setup = self._req("POST", "/api/auth/setup", {"username": "admin", "password": "AdminSecurePassword1"})
        self.assertEqual(st, 200)
        token = setup["token"]

        # Dashboard shows MT5 disconnected honestly
        st, dash = self._req("GET", "/api/dashboard", token=token)
        self.assertEqual(st, 200)
        self.assertFalse(dash["mt5_bridge"]["connected"])
        self.assertFalse(dash["config"]["live_trading_enabled"])
        self.assertTrue(dash["config"]["paper_test_mode"])

        # Update config to AUTO_SIGNALS_WITH_APPROVAL
        st, cfg_res = self._req("PUT", "/api/config", {"trading_mode": "AUTO_SIGNALS_WITH_APPROVAL"}, token=token)
        self.assertEqual(st, 200)
        self.assertEqual(cfg_res["config"]["trading_mode"], "AUTO_SIGNALS_WITH_APPROVAL")

        # Execute manual order in isolated test mode
        st, ord_res = self._req(
            "POST",
            "/api/trades/manual",
            {
                "symbol": "EURUSD",
                "direction": "BUY",
                "entry_price": 1.08500,
                "stop_loss": 1.08250,
                "take_profit": 1.09000,
            },
            token=token,
        )
        self.assertEqual(st, 200)
        self.assertTrue(ord_res["ok"])
        trade_id = ord_res["trade_id"]

        # Close trade and inspect learning report
        st, close_res = self._req(
            "POST",
            f"/api/trades/{trade_id}/close",
            {"close_price": 1.09000, "profit_usd": 10.0, "commission": -0.3, "swap": 0.0, "reason": "TP Hit"},
            token=token,
        )
        self.assertEqual(st, 200)

        st, report = self._req("GET", "/api/learning/report", token=token)
        self.assertEqual(st, 200)
        self.assertEqual(report["report"]["total_closed_trades"], 1)
        self.assertFalse(report["report"]["data_sufficient"])


if __name__ == "__main__":
    unittest.main()
