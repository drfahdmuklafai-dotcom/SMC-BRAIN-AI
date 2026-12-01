"""
Unified SMC BRAIN AI Application Core.
Routes every API request through authenticated handlers, input validation,
SMC analysis, Risk Management, MT5 Bridge, WhatsApp Cloud API, and Learning Engine.
"""

from __future__ import annotations

import json
import os
from typing import Any

from backend.gemini_service import GEMINI_MODEL, GeminiService
from backend.security import SecurityManager, hash_password
from backend.vault import ALLOWED_SECRET_KEYS, SecretVault
from database.db import DatabaseManager, utc_now_iso
from learning_engine.analytics import LearningEngine
from risk_management.risk_engine import ALLOWED_MULTIPLIERS, ALLOWED_MULTI_TRADE_COUNTS, RiskEngine
from smc_engine.analyzer import SMCAnalyzer
from smc_engine.models import Candle
from trade_execution.executor import VALID_TRADING_MODES, TradeExecutor
from whatsapp_integration.cloud_api import WhatsAppCloudService


class SMCBrainApplication:
    def __init__(self, db_path: str | None = None) -> None:
        self.db = DatabaseManager(db_path=db_path)
        self.vault = SecretVault(self.db)
        self.security = SecurityManager(self.db, vault=self.vault)
        self.smc = SMCAnalyzer()
        self.risk = RiskEngine(self.db)
        self.executor = TradeExecutor(self.db, self.risk)
        self.whatsapp = WhatsAppCloudService(self.db, self.executor, vault=self.vault)
        self.gemini = GeminiService(self.vault)
        self.learning = LearningEngine(self.db)

    def handle_request(
        self,
        method: str,
        path: str,
        headers: dict[str, str],
        raw_body: bytes = b"",
        query: dict[str, str] | None = None,
        client_ip: str = "127.0.0.1",
    ) -> tuple[int, dict[str, Any] | str]:
        q = query or {}
        norm_headers = {k.lower(): v for k, v in headers.items()}

        # Rate limiting
        is_auth_path = path.startswith("/api/auth/")
        limit = 20 if is_auth_path else 180
        if not self.security.rate_limiter.allow(f"{client_ip}:{is_auth_path}", max_requests=limit):
            return 429, {"ok": False, "error": "تم تجاوز الحد المسموح للطلبات (Rate Limit)."}

        # Public health endpoint (non-sensitive)
        if method == "GET" and path == "/api/health":
            return 200, {"ok": True, "service": "SMC BRAIN AI", "timestamp": utc_now_iso()}

        # Auth status & bootstrap/login
        if method == "GET" and path == "/api/auth/status":
            user = self.security.authenticate_bearer(norm_headers.get("authorization", ""))
            return 200, {
                "ok": True,
                "needs_setup": self.security.needs_initial_setup(),
                "authenticated": user is not None,
                "user": user,
            }

        if method == "POST" and path == "/api/auth/setup":
            data = self._parse_json(raw_body)
            if data is None:
                return 400, {"ok": False, "error": "JSON غير صالح."}
            res = self.security.setup_initial_admin(
                str(data.get("username", "admin")),
                str(data.get("password", "")),
                ip_address=client_ip,
            )
            return (200 if res.get("ok") else 400), res

        if method == "POST" and path == "/api/auth/login":
            data = self._parse_json(raw_body)
            if data is None:
                return 400, {"ok": False, "error": "JSON غير صالح."}
            res = self.security.login(
                str(data.get("username", "admin")),
                str(data.get("password", "")),
                ip_address=client_ip,
            )
            return (200 if res.get("ok") else 401), res

        if method == "POST" and path == "/api/auth/logout":
            self.security.revoke_session(norm_headers.get("authorization", ""))
            return 200, {"ok": True}

        # Official Meta WhatsApp Cloud API Webhook (uses Meta HMAC signature, not user session)
        if path == "/api/whatsapp/webhook":
            if method == "GET":
                ok, challenge = self.whatsapp.verify_webhook_challenge(
                    q.get("hub.mode", ""),
                    q.get("hub.verify_token", ""),
                    q.get("hub.challenge", ""),
                )
                return (200 if ok else 403), challenge
            if method == "POST":
                return self.whatsapp.process_webhook_payload(
                    raw_body, norm_headers.get("x-hub-signature-256", "")
                )

        # MT5 Expert Advisor Bridge endpoints (authenticated via MT5_BRIDGE_SECRET)
        if path.startswith("/api/mt5-bridge/"):
            if not self.security.verify_mt5_bridge_auth(norm_headers):
                self.db.log_audit(
                    "mt5_bridge",
                    "MT5",
                    "UNAUTHORIZED_MT5_BRIDGE_REQUEST",
                    path,
                    {},
                    ip_address=client_ip,
                    severity="CRITICAL",
                )
                return 401, {"ok": False, "error": "مصادقة جسر MetaTrader 5 غير صالحة."}
            return self._handle_mt5_bridge(method, path, raw_body)

        # All remaining /api/* endpoints require authenticated user session
        user = self.security.authenticate_bearer(norm_headers.get("authorization", ""))
        if user is None:
            return 401, {"ok": False, "error": "مطلوب تسجيل الدخول للوصول إلى هذا المورد."}

        return self._handle_authenticated_route(method, path, raw_body, q, user, client_ip)

    def _parse_json(self, raw_body: bytes) -> dict[str, Any] | None:
        if not raw_body:
            return {}
        try:
            parsed = json.loads(raw_body.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def _handle_mt5_bridge(self, method: str, path: str, raw_body: bytes) -> tuple[int, dict[str, Any]]:
        data = self._parse_json(raw_body)
        if data is None:
            return 400, {"ok": False, "error": "JSON غير صالح."}

        if method == "POST" and path == "/api/mt5-bridge/heartbeat":
            now = utc_now_iso()
            self.db.execute(
                """
                UPDATE mt5_bridge_state
                SET connected = 1, account_login = ?, server_name = ?, broker_company = ?,
                    account_currency = ?, balance = ?, equity = ?, margin = ?,
                    free_margin = ?, margin_level = ?, is_demo = ?, ea_version = ?,
                    broker_time = ?, last_heartbeat_at = ?
                WHERE id = 1
                """,
                (
                    str(data.get("account_login", "")),
                    str(data.get("server_name", "")),
                    str(data.get("broker_company", "")),
                    str(data.get("account_currency", "USD")),
                    float(data.get("balance", 0.0)),
                    float(data.get("equity", 0.0)),
                    float(data.get("margin", 0.0)),
                    float(data.get("free_margin", 0.0)),
                    float(data.get("margin_level", 0.0)),
                    1 if bool(data.get("is_demo", True)) else 0,
                    str(data.get("ea_version", "1.0.0")),
                    str(data.get("broker_time", now)),
                    now,
                ),
            )
            # Update symbol specs if provided
            for sym in data.get("symbols", []):
                self.db.execute(
                    """
                    INSERT INTO mt5_symbols (
                        symbol, digits, point, tick_size, tick_value, contract_size,
                        volume_min, volume_max, volume_step, spread_points, stops_level,
                        bid, ask, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(symbol) DO UPDATE SET
                        digits = excluded.digits, point = excluded.point,
                        tick_size = excluded.tick_size, tick_value = excluded.tick_value,
                        contract_size = excluded.contract_size, volume_min = excluded.volume_min,
                        volume_max = excluded.volume_max, volume_step = excluded.volume_step,
                        spread_points = excluded.spread_points, stops_level = excluded.stops_level,
                        bid = excluded.bid, ask = excluded.ask, updated_at = excluded.updated_at
                    """,
                    (
                        str(sym["symbol"]),
                        int(sym["digits"]),
                        float(sym["point"]),
                        float(sym["tick_size"]),
                        float(sym["tick_value"]),
                        float(sym["contract_size"]),
                        float(sym["volume_min"]),
                        float(sym["volume_max"]),
                        float(sym["volume_step"]),
                        int(sym.get("spread_points", 0)),
                        int(sym.get("stops_level", 0)),
                        float(sym.get("bid", 0.0)),
                        float(sym.get("ask", 0.0)),
                        now,
                    ),
                )
            sync_info = self.executor.sync_mt5_positions(data.get("open_positions", []))
            pending_orders = self.executor.fetch_pending_orders_for_mt5()
            cfg = self.db.get_all_config()
            state = sync_info["daily_protection"]
            close_system_now = bool(
                int(state["is_halted"]) == 1 and cfg.get("daily_loss_action") == "HALT_AND_CLOSE_SYSTEM"
            )
            return 200, {
                "ok": True,
                "pending_orders": pending_orders,
                "halt_active": bool(int(state["is_halted"]) == 1),
                "close_system_trades": close_system_now,
            }

        if method == "POST" and path == "/api/mt5-bridge/execution-report":
            res = self.executor.report_mt5_execution(data)
            return (200 if res.get("ok") else 400), res

        if method == "POST" and path == "/api/mt5-bridge/candles":
            # Receive live candles from MT5 EA and run SMC Engine!
            symbol = str(data.get("symbol", "")).upper()
            ltf_tf = str(data.get("ltf_timeframe", "M15"))
            htf_tf = str(data.get("htf_timeframe", "H1"))
            ltf_candles = [Candle(**c) for c in data.get("ltf_candles", [])]
            htf_candles = [Candle(**c) for c in data.get("htf_candles", [])]
            min_score = int(self.db.get_config_value("min_signal_score", 65))
            sig, analyses = self.smc.evaluate_setup(
                symbol=symbol,
                ltf_candles=ltf_candles,
                htf_candles=htf_candles,
                ltf_timeframe=ltf_tf,
                htf_timeframe=htf_tf,
                min_score=min_score,
            )
            mode_res = None
            if sig is not None:
                mode_res = self.executor.handle_new_signal_by_mode(sig)
                if mode_res.get("action") in ("SIGNAL_ONLY", "AWAITING_APPROVAL"):
                    self.whatsapp.broadcast_alert(self.whatsapp.format_signal_alert(mode_res["signal"]))
            return 200, {
                "ok": True,
                "signal_generated": sig is not None,
                "signal_result": mode_res,
                "analysis": {k: v.to_dict() for k, v in analyses.items()},
            }

        return 404, {"ok": False, "error": "مسار جسر MT5 غير موجود."}

    def _handle_authenticated_route(
        self,
        method: str,
        path: str,
        raw_body: bytes,
        q: dict[str, str],
        user: dict[str, Any],
        client_ip: str,
    ) -> tuple[int, dict[str, Any]]:
        data = self._parse_json(raw_body)
        if data is None:
            return 400, {"ok": False, "error": "JSON غير صالح."}

        if method == "GET" and path == "/api/dashboard":
            cfg = self.db.get_all_config()
            state = self.risk.refresh_daily_pnl_and_check_limit()
            bridge = self.db.query_one("SELECT * FROM mt5_bridge_state WHERE id = 1")
            mt5_connected = self.executor.is_mt5_connected()
            is_test = 1 if bool(cfg.get("paper_test_mode", True)) else 0
            open_trades = self.db.query_all(
                "SELECT * FROM trades WHERE status = 'OPEN' AND is_test_mode = ? ORDER BY opened_at DESC",
                (is_test,),
            )
            pending_signals = self.db.query_all(
                "SELECT * FROM smc_signals WHERE status = 'PENDING' AND is_test_mode = ? ORDER BY created_at DESC LIMIT 20",
                (is_test,),
            )
            recent_closed = self.db.query_all(
                "SELECT * FROM trades WHERE status = 'CLOSED' AND is_test_mode = ? ORDER BY closed_at DESC LIMIT 20",
                (is_test,),
            )
            return 200, {
                "ok": True,
                "config": cfg,
                "daily_protection": state,
                "mt5_bridge": {
                    **(bridge or {}),
                    "connected": mt5_connected,
                },
                "open_trades": open_trades,
                "pending_signals": pending_signals,
                "recent_closed_trades": recent_closed,
                "whatsapp_configured": self.whatsapp.is_configured(),
            }

        if method == "GET" and path == "/api/config":
            return 200, {"ok": True, "config": self.db.get_all_config()}

        if method == "PUT" and path == "/api/config":
            return self._update_config(data, user["username"], client_ip)

        if method == "GET" and path == "/api/markets/symbols":
            symbols = self.db.query_all("SELECT * FROM mt5_symbols ORDER BY symbol ASC")
            return 200, {
                "ok": True,
                "mt5_connected": self.executor.is_mt5_connected(),
                "monitored_pairs": self.db.get_config_value("monitored_pairs", []),
                "symbols": symbols,
            }

        if method == "POST" and path == "/api/smc/analyze":
            symbol = str(data.get("symbol", "EURUSD")).upper()
            ltf_tf = str(data.get("ltf_timeframe", "M15"))
            htf_tf = str(data.get("htf_timeframe", "H1"))
            ltf_raw = data.get("ltf_candles", [])
            htf_raw = data.get("htf_candles", [])
            if not isinstance(ltf_raw, list) or not isinstance(htf_raw, list) or not ltf_raw or not htf_raw:
                return 400, {"ok": False, "error": "يجب تزويد بيانات الشموع الحقيقية (LTF و HTF) لإجراء تحليل SMC."}
            try:
                ltf_candles = [Candle(**c) for c in ltf_raw]
                htf_candles = [Candle(**c) for c in htf_raw]
            except Exception as exc:
                return 400, {"ok": False, "error": f"تنسيق الشموع غير صالح: {exc}"}

            min_score = int(self.db.get_config_value("min_signal_score", 65))
            sig, analyses = self.smc.evaluate_setup(
                symbol=symbol,
                ltf_candles=ltf_candles,
                htf_candles=htf_candles,
                ltf_timeframe=ltf_tf,
                htf_timeframe=htf_tf,
                min_score=min_score,
            )
            mode_res = None
            if sig is not None and bool(data.get("persist_signal", True)):
                mode_res = self.executor.handle_new_signal_by_mode(sig)
            return 200, {
                "ok": True,
                "signal": sig.to_dict() if sig else None,
                "mode_action": mode_res,
                "analysis": {k: v.to_dict() for k, v in analyses.items()},
            }

        if method == "GET" and path == "/api/signals":
            is_test = 1 if bool(self.db.get_config_value("paper_test_mode", True)) else 0
            rows = self.db.query_all(
                "SELECT * FROM smc_signals WHERE is_test_mode = ? ORDER BY created_at DESC LIMIT 100",
                (is_test,),
            )
            return 200, {"ok": True, "signals": rows}

        if method == "POST" and path.startswith("/api/signals/") and path.endswith("/approve"):
            sig_id = path.split("/")[3]
            res = self.executor.approve_and_execute_signal(sig_id, actor=user["username"], source="UI")
            return (200 if res.get("ok") else 400), res

        if method == "POST" and path.startswith("/api/signals/") and path.endswith("/reject"):
            sig_id = path.split("/")[3]
            res = self.executor.reject_signal(sig_id, actor=user["username"], reason=str(data.get("reason", "رفض يدوي")))
            return (200 if res.get("ok") else 400), res

        if method == "POST" and path == "/api/trades/manual":
            symbol = str(data.get("symbol", "")).upper().strip()
            direction = str(data.get("direction", "")).upper().strip()
            if direction not in ("BUY", "SELL") or not symbol:
                return 400, {"ok": False, "error": "الزوج والاتجاه (BUY/SELL) مطلوبان."}
            try:
                entry = float(data["entry_price"])
                sl = float(data["stop_loss"])
                tp = float(data["take_profit"])
            except (KeyError, ValueError, TypeError):
                return 400, {"ok": False, "error": "أسعار الدخول ووقف الخسارة وجني الأرباح مطلوبة كأرقام."}
            res = self.executor.execute_order(
                symbol=symbol,
                direction=direction,
                entry_price=entry,
                stop_loss=sl,
                take_profit=tp,
                timeframe=str(data.get("timeframe", "M15")),
                smc_pattern=str(data.get("smc_pattern", "MANUAL_EXECUTION")),
                idempotency_key=data.get("idempotency_key"),
                actor=user["username"],
            )
            return (200 if res.get("ok") else 400), res

        if method == "POST" and path.startswith("/api/trades/") and path.endswith("/close"):
            trade_id = path.split("/")[3]
            try:
                close_price = float(data["close_price"])
                profit_usd = float(data["profit_usd"])
            except (KeyError, ValueError, TypeError):
                return 400, {"ok": False, "error": "سعر الإغلاق والربح/الخسارة مطلوبان."}
            res = self.executor.close_trade(
                trade_id=trade_id,
                close_price=close_price,
                profit_usd=profit_usd,
                commission=float(data.get("commission", 0.0)),
                swap=float(data.get("swap", 0.0)),
                win_loss_reason=str(data.get("reason", "")),
                actor=user["username"],
            )
            return (200 if res.get("ok") else 400), res

        if method == "GET" and path == "/api/trades/open":
            is_test = 1 if bool(self.db.get_config_value("paper_test_mode", True)) else 0
            rows = self.db.query_all(
                "SELECT * FROM trades WHERE status = 'OPEN' AND is_test_mode = ? ORDER BY opened_at DESC",
                (is_test,),
            )
            return 200, {"ok": True, "trades": rows}

        if method == "GET" and path == "/api/trades/history":
            is_test = 1 if bool(self.db.get_config_value("paper_test_mode", True)) else 0
            rows = self.db.query_all(
                "SELECT * FROM trades WHERE status = 'CLOSED' AND is_test_mode = ? ORDER BY closed_at DESC LIMIT 200",
                (is_test,),
            )
            return 200, {"ok": True, "trades": rows}

        if method == "POST" and path == "/api/risk/reset-daily-loss":
            confirm = bool(data.get("confirm", False))
            try:
                state = self.risk.manual_reset_daily_protection(actor=user["username"], confirm=confirm)
                return 200, {"ok": True, "daily_protection": state}
            except ValueError as exc:
                return 400, {"ok": False, "error": str(exc)}

        if method == "GET" and path == "/api/learning/report":
            is_test = bool(self.db.get_config_value("paper_test_mode", True))
            report = self.learning.generate_report(include_test_mode=is_test)
            return 200, {"ok": True, "report": report}

        if method == "GET" and path == "/api/whatsapp/status":
            logs = self.db.query_all(
                "SELECT id, direction, phone_number, command_or_type, status, signature_valid, created_at FROM whatsapp_messages ORDER BY id DESC LIMIT 30"
            )
            return 200, {
                "ok": True,
                "configured": self.whatsapp.is_configured(),
                "allowed_numbers_count": len(self.whatsapp.allowed_numbers()),
                "notifications_enabled": bool(self.db.get_config_value("whatsapp_notifications_enabled", True)),
                "recent_messages": logs,
            }

        if method == "POST" and path == "/api/whatsapp/test-send":
            phone = str(data.get("phone", ""))
            msg = str(data.get("message", "اختبار اتصال SMC BRAIN AI عبر WhatsApp Cloud API"))
            res = self.whatsapp.send_text_message(phone, msg)
            return (200 if res.get("ok") else 400), res

        if method == "GET" and path == "/api/security/audit-logs":
            logs = self.db.query_all("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 100")
            return 200, {"ok": True, "logs": logs}

        if method == "POST" and path == "/api/security/backup":
            backup_path = self.db.backup_database()
            self.db.log_audit(user["username"], "USER", "DATABASE_BACKUP", str(backup_path.name), {}, ip_address=client_ip)
            return 200, {"ok": True, "backup_file": backup_path.name}

        if method == "POST" and path == "/api/security/set-mt5-secret":
            secret = str(data.get("secret", "")).strip()
            if len(secret) < 16:
                return 400, {"ok": False, "error": "مفتاح جسر MT5 يجب أن يكون 16 حرفاً على الأقل."}
            self.vault.set_secret("MT5_BRIDGE_SECRET", secret, user["username"])
            self.db.set_config_value("mt5_bridge_secret_hash", hash_password(secret), user["username"])
            return 200, {"ok": True}

        if method == "GET" and path == "/api/connections/status":
            return 200, self._get_connections_status()

        if method == "PUT" and path == "/api/connections/mt5":
            backend_url = str(data.get("backend_url", "")).strip()
            mt5_secret = str(data.get("mt5_bridge_secret", "")).strip()
            if backend_url:
                if not (backend_url.startswith("https://") or backend_url.startswith("http://")):
                    return 400, {"ok": False, "error": "عنوان خادم Backend يجب أن يبدأ بـ https:// أو http://"}
                self.db.set_config_value("mt5_backend_url", backend_url.rstrip("/"), user["username"])
            if mt5_secret:
                if len(mt5_secret) < 16:
                    return 400, {"ok": False, "error": "مفتاح MT5_BRIDGE_SECRET يجب أن يكون 16 حرفاً على الأقل."}
                self.vault.set_secret("MT5_BRIDGE_SECRET", mt5_secret, user["username"])
                self.db.set_config_value("mt5_bridge_secret_hash", hash_password(mt5_secret), user["username"])
            return 200, {"ok": True, "connections": self._get_connections_status()}

        if method == "POST" and path == "/api/connections/mt5/test":
            status_obj = self._get_connections_status()["mt5"]
            if not status_obj["secret_status"]["configured"]:
                return 200, {
                    "ok": False,
                    "connected": False,
                    "price_feed_active": False,
                    "message": "مفتاح MT5_BRIDGE_SECRET غير مضبوط بعد. احفظه أولاً ثم أدخله في الخبير الآلي.",
                    "mt5": status_obj,
                }
            if not status_obj["connected"]:
                return 200, {
                    "ok": False,
                    "connected": False,
                    "price_feed_active": status_obj["price_feed_active"],
                    "message": "المفتاح محفوظ، لكن منصة MT5 غير متصلة حالياً (لم تصل نبضة من الخبير الآلي خلال آخر 30 ثانية).",
                    "mt5": status_obj,
                }
            return 200, {
                "ok": True,
                "connected": True,
                "price_feed_active": status_obj["price_feed_active"],
                "message": (
                    "متصل فعلياً بمنصة MT5 ويتم استقبال الأسعار."
                    if status_obj["price_feed_active"]
                    else "متصل بمنصة MT5 لكن لم تصل بيانات أسعار محدثة خلال آخر 60 ثانية."
                ),
                "mt5": status_obj,
            }

        if method == "PUT" and path == "/api/connections/gemini":
            api_key = str(data.get("gemini_api_key", "")).strip()
            if len(api_key) < 16:
                return 400, {"ok": False, "error": "مفتاح GEMINI_API_KEY غير صالح أو قصير جداً."}
            self.vault.set_secret("GEMINI_API_KEY", api_key, user["username"])
            return 200, {"ok": True, "connections": self._get_connections_status()}

        if method == "POST" and path == "/api/connections/gemini/test":
            res = self.gemini.test_connection()
            self.db.set_config_value(
                "gemini_last_test",
                {"ok": res["ok"], "message": res["message"], "tested_at": utc_now_iso()},
                user["username"],
            )
            return 200, {**res, "connections": self._get_connections_status()}

        if method == "POST" and path == "/api/connections/gemini/explain-smc":
            symbol = str(data.get("symbol", "EURUSD")).upper()
            analysis = data.get("analysis") or {}
            signal = data.get("signal")
            res = self.gemini.explain_smc_analysis(symbol, analysis, signal)
            return (200 if res.get("ok") else 400), res

        if method == "PUT" and path == "/api/connections/whatsapp":
            mapping = {
                "whatsapp_access_token": "WHATSAPP_ACCESS_TOKEN",
                "whatsapp_phone_number_id": "WHATSAPP_PHONE_NUMBER_ID",
                "whatsapp_verify_token": "WHATSAPP_VERIFY_TOKEN",
                "whatsapp_app_secret": "WHATSAPP_APP_SECRET",
                "whatsapp_allowed_numbers": "WHATSAPP_ALLOWED_NUMBERS",
            }
            updated = 0
            for field, secret_key in mapping.items():
                val = str(data.get(field, "")).strip()
                if val:
                    self.vault.set_secret(secret_key, val, user["username"])
                    updated += 1
            if updated == 0:
                return 400, {"ok": False, "error": "أدخل حقلاً واحداً على الأقل لحفظه."}
            return 200, {"ok": True, "connections": self._get_connections_status()}

        if method == "POST" and path == "/api/connections/whatsapp/test":
            res = self.whatsapp.test_connection()
            self.db.set_config_value(
                "whatsapp_last_test",
                {"ok": res["ok"], "message": res["message"], "tested_at": utc_now_iso()},
                user["username"],
            )
            return 200, {**res, "connections": self._get_connections_status()}

        if method == "DELETE" and path.startswith("/api/connections/secret/"):
            secret_name = path.split("/api/connections/secret/", 1)[1].strip().upper()
            if secret_name not in ALLOWED_SECRET_KEYS:
                return 400, {"ok": False, "error": "اسم المفتاح غير صالح."}
            self.vault.delete_secret(secret_name, user["username"])
            if secret_name == "MT5_BRIDGE_SECRET":
                self.db.set_config_value("mt5_bridge_secret_hash", "", user["username"])
            return 200, {"ok": True, "deleted": secret_name, "connections": self._get_connections_status()}

        return 404, {"ok": False, "error": "المسار غير موجود."}

    def _get_connections_status(self) -> dict[str, Any]:
        from datetime import datetime, timezone

        bridge = self.db.query_one("SELECT * FROM mt5_bridge_state WHERE id = 1") or {}
        mt5_connected = self.executor.is_mt5_connected(stale_seconds=30)
        sym_rows = self.db.query_all("SELECT symbol, updated_at FROM mt5_symbols")
        now = datetime.now(timezone.utc)
        fresh_symbols = 0
        latest_price_at = None
        for r in sym_rows:
            try:
                ts = datetime.fromisoformat(r["updated_at"])
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if latest_price_at is None or r["updated_at"] > latest_price_at:
                    latest_price_at = r["updated_at"]
                if (now - ts).total_seconds() <= 60:
                    fresh_symbols += 1
            except Exception:
                pass

        default_url = os.environ.get("APP_URL", "").strip()
        if default_url == "MY_APP_URL":
            default_url = ""
        backend_url = str(self.db.get_config_value("mt5_backend_url", default_url) or default_url)
        gemini_last = self.db.get_config_value("gemini_last_test", None)
        wa_last = self.db.get_config_value("whatsapp_last_test", None)

        return {
            "mt5": {
                "connected": mt5_connected,
                "price_feed_active": mt5_connected and fresh_symbols > 0,
                "fresh_symbols_count": fresh_symbols,
                "total_symbols_count": len(sym_rows),
                "latest_price_at": latest_price_at,
                "backend_url": backend_url,
                "account_login": bridge.get("account_login", ""),
                "server_name": bridge.get("server_name", ""),
                "last_heartbeat_at": bridge.get("last_heartbeat_at"),
                "secret_status": self.vault.get_secret_status("MT5_BRIDGE_SECRET"),
            },
            "gemini": {
                "model": GEMINI_MODEL,
                "configured": self.gemini.is_configured(),
                "secret_status": self.vault.get_secret_status("GEMINI_API_KEY"),
                "last_test": gemini_last,
            },
            "whatsapp": {
                "configured": self.whatsapp.is_configured(),
                "access_token": self.vault.get_secret_status("WHATSAPP_ACCESS_TOKEN"),
                "phone_number_id": self.vault.get_secret_status("WHATSAPP_PHONE_NUMBER_ID"),
                "verify_token": self.vault.get_secret_status("WHATSAPP_VERIFY_TOKEN"),
                "app_secret": self.vault.get_secret_status("WHATSAPP_APP_SECRET"),
                "allowed_numbers": self.vault.get_secret_status("WHATSAPP_ALLOWED_NUMBERS"),
                "last_test": wa_last,
            },
        }

    def _update_config(self, data: dict[str, Any], actor: str, client_ip: str) -> tuple[int, dict[str, Any]]:
        updates: dict[str, Any] = {}

        if "trading_mode" in data:
            mode = str(data["trading_mode"])
            if mode not in VALID_TRADING_MODES:
                return 400, {"ok": False, "error": "وضع التشغيل غير صالح."}
            updates["trading_mode"] = mode

        if "paper_test_mode" in data:
            paper = bool(data["paper_test_mode"])
            updates["paper_test_mode"] = paper
            if paper:
                updates["live_trading_enabled"] = False

        if "live_trading_enabled" in data:
            live = bool(data["live_trading_enabled"])
            if live and not bool(data.get("explicit_live_confirmation", False)):
                return 400, {
                    "ok": False,
                    "error": "تفعيل التداول الحقيقي يتطلب تأكيداً صريحاً من المستخدم.",
                }
            updates["live_trading_enabled"] = live
            if live:
                updates["paper_test_mode"] = False

        if "trade_mode" in data:
            tm = str(data["trade_mode"])
            if tm not in ("SINGLE", "MULTIPLE"):
                return 400, {"ok": False, "error": "وضع عدد الصفقات يجب أن يكون SINGLE أو MULTIPLE."}
            updates["trade_mode"] = tm
            if tm == "SINGLE":
                updates["max_open_trades"] = 1

        if "max_open_trades" in data:
            val = int(data["max_open_trades"])
            effective_tm = updates.get("trade_mode", self.db.get_config_value("trade_mode", "SINGLE"))
            if effective_tm == "SINGLE":
                updates["max_open_trades"] = 1
            elif val not in ALLOWED_MULTI_TRADE_COUNTS:
                return 400, {"ok": False, "error": "عدد الصفقات المسموح به في الوضع المتعدد: 2 أو 3 أو 5 أو 10."}
            else:
                updates["max_open_trades"] = val

        if "risk_amount_usd" in data:
            amt = float(data["risk_amount_usd"])
            if amt <= 0 or amt > 10000:
                return 400, {"ok": False, "error": "مبلغ الصفقة غير صالح."}
            updates["risk_amount_usd"] = round(amt, 2)

        if "risk_preset" in data:
            updates["risk_preset"] = str(data["risk_preset"])

        if "multipliers_enabled" in data:
            updates["multipliers_enabled"] = bool(data["multipliers_enabled"])

        if "multiplier_factor" in data:
            mf = float(data["multiplier_factor"])
            if mf not in ALLOWED_MULTIPLIERS:
                return 400, {"ok": False, "error": "معامل المضاعفة المسموح به: 1.5 أو 2 أو 3 فقط."}
            updates["multiplier_factor"] = mf

        if "max_multiplier_steps" in data:
            steps = int(data["max_multiplier_steps"])
            if steps < 1 or steps > 6:
                return 400, {"ok": False, "error": "الحد الأقصى لخطوات المضاعفة بين 1 و 6."}
            updates["max_multiplier_steps"] = steps

        if "max_trade_amount_usd" in data:
            mta = float(data["max_trade_amount_usd"])
            if mta <= 0:
                return 400, {"ok": False, "error": "الحد الأقصى لمبلغ الصفقة غير صالح."}
            updates["max_trade_amount_usd"] = round(mta, 2)

        if "max_consecutive_losses" in data:
            mcl = int(data["max_consecutive_losses"])
            if mcl < 1 or mcl > 10:
                return 400, {"ok": False, "error": "الحد الأقصى للخسائر المتتالية بين 1 و 10."}
            updates["max_consecutive_losses"] = mcl

        if "max_total_exposure_usd" in data:
            mte = float(data["max_total_exposure_usd"])
            if mte <= 0:
                return 400, {"ok": False, "error": "الحد الأقصى للتعرض الإجمالي غير صالح."}
            updates["max_total_exposure_usd"] = round(mte, 2)

        if "daily_loss_limit_usd" in data:
            dll = float(data["daily_loss_limit_usd"])
            if dll <= 0:
                return 400, {"ok": False, "error": "حد الخسارة اليومية يجب أن يكون أكبر من صفر."}
            updates["daily_loss_limit_usd"] = round(dll, 2)

        if "daily_loss_action" in data:
            dla = str(data["daily_loss_action"])
            if dla not in ("HALT_NEW_ONLY", "HALT_AND_CLOSE_SYSTEM"):
                return 400, {"ok": False, "error": "إجراء حد الخسارة اليومية غير صالح."}
            updates["daily_loss_action"] = dla

        if "monitored_pairs" in data and isinstance(data["monitored_pairs"], list):
            clean_pairs = [str(p).upper().strip() for p in data["monitored_pairs"] if str(p).strip()]
            if not clean_pairs:
                return 400, {"ok": False, "error": "يجب اختيار زوج واحد على الأقل للمراقبة."}
            updates["monitored_pairs"] = clean_pairs

        if "whatsapp_notifications_enabled" in data:
            updates["whatsapp_notifications_enabled"] = bool(data["whatsapp_notifications_enabled"])

        if "min_signal_score" in data:
            sc = int(data["min_signal_score"])
            if sc < 40 or sc > 95:
                return 400, {"ok": False, "error": "حد التقييم الأدنى بين 40 و 95."}
            updates["min_signal_score"] = sc

        if "max_spread_points" in data:
            sp = int(data["max_spread_points"])
            if sp < 1 or sp > 500:
                return 400, {"ok": False, "error": "الحد الأقصى للسبريد غير صالح."}
            updates["max_spread_points"] = sp

        for k, v in updates.items():
            self.db.set_config_value(k, v, actor)

        self.db.log_audit(actor, "USER", "CONFIG_UPDATED", "system_config", updates, ip_address=client_ip)
        return 200, {"ok": True, "config": self.db.get_all_config()}
