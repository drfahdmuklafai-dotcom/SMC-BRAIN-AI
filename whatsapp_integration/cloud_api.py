"""
Official Meta WhatsApp Business Platform Cloud API Service.
- Verifies Webhook challenge (GET) and X-Hub-Signature-256 HMAC-SHA256 (POST)
- Authorizes sender phone numbers against WHATSAPP_ALLOWED_NUMBERS
- Prevents replay attacks via wa_message_id deduplication
- Parses & executes: APPROVE <SIGNAL_ID>, REJECT <SIGNAL_ID>, START, STOP, STATUS, OPEN TRADES
- Sends template-compliant and formatted trade/risk/connection alerts via Meta Graph API
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from database.db import DatabaseManager, utc_now_iso
from trade_execution.executor import TradeExecutor


def _normalize_phone(phone: str) -> str:
    return re.sub(r"[^0-9]", "", phone or "")


class WhatsAppCloudService:
    def __init__(self, db: DatabaseManager, executor: TradeExecutor, vault: Any = None) -> None:
        self.db = db
        self.executor = executor
        self.vault = vault

    def _resolve(self, name: str) -> str:
        if self.vault is not None:
            val = self.vault.get_secret(name)
            if val:
                return val
        return os.environ.get(name, "").strip()

    @property
    def api_version(self) -> str:
        return os.environ.get("WHATSAPP_API_VERSION", "v21.0")

    @property
    def access_token(self) -> str:
        return self._resolve("WHATSAPP_ACCESS_TOKEN")

    @property
    def phone_number_id(self) -> str:
        return self._resolve("WHATSAPP_PHONE_NUMBER_ID")

    @property
    def verify_token(self) -> str:
        return self._resolve("WHATSAPP_VERIFY_TOKEN")

    @property
    def app_secret(self) -> str:
        return self._resolve("WHATSAPP_APP_SECRET")

    def allowed_numbers(self) -> set[str]:
        raw = self._resolve("WHATSAPP_ALLOWED_NUMBERS")
        return {_normalize_phone(n) for n in raw.split(",") if _normalize_phone(n)}

    def is_configured(self) -> bool:
        return bool(self.access_token and self.phone_number_id and self.app_secret)

    def test_connection(self) -> dict[str, Any]:
        token = self.access_token
        phone_id = self.phone_number_id
        if not token or not phone_id:
            return {
                "ok": False,
                "connected": False,
                "message": "بيانات WHATSAPP_ACCESS_TOKEN أو WHATSAPP_PHONE_NUMBER_ID غير مكتملة.",
            }
        url = f"https://graph.facebook.com/{self.api_version}/{phone_id}?fields=display_phone_number,verified_name"
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {token}"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                info = json.loads(resp.read().decode("utf-8"))
                return {
                    "ok": True,
                    "connected": True,
                    "display_phone_number": info.get("display_phone_number", ""),
                    "verified_name": info.get("verified_name", ""),
                    "message": "تم التحقق من اتصال Meta WhatsApp Cloud API بنجاح.",
                }
        except urllib.error.HTTPError as exc:
            err_text = exc.read().decode("utf-8", errors="replace").replace(token, "***")
            return {
                "ok": False,
                "connected": False,
                "message": f"رفضت منصة Meta التحقق (HTTP {exc.code}): {err_text[:160]}",
            }
        except Exception as exc:
            return {
                "ok": False,
                "connected": False,
                "message": f"تعذر الوصول إلى Meta Cloud API: {str(exc).replace(token, '***')}",
            }

    def verify_webhook_challenge(self, mode: str, token: str, challenge: str) -> tuple[bool, str]:
        if mode == "subscribe" and self.verify_token and hmac.compare_digest(token, self.verify_token):
            return True, challenge
        return False, "Forbidden"

    def verify_signature(self, raw_body: bytes, signature_header: str) -> bool:
        if not self.app_secret:
            return False
        if not signature_header or not signature_header.startswith("sha256="):
            return False
        provided = signature_header.split("=", 1)[1].strip().lower()
        expected = hmac.new(
            self.app_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest().lower()
        return hmac.compare_digest(provided, expected)

    def send_text_message(self, to_phone: str, body_text: str) -> dict[str, Any]:
        clean_phone = _normalize_phone(to_phone)
        if not clean_phone:
            return {"ok": False, "error": "رقم الهاتف غير صالح."}

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "text",
            "text": {"preview_url": False, "body": body_text},
        }
        return self._dispatch_graph_api(clean_phone, "TEXT", payload)

    def send_template_message(
        self,
        to_phone: str,
        template_name: str,
        language_code: str = "ar",
        body_parameters: list[str] | None = None,
    ) -> dict[str, Any]:
        """Use Meta-approved templates when initiating business alerts outside 24h window."""
        clean_phone = _normalize_phone(to_phone)
        components = []
        if body_parameters:
            components.append(
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": str(p)} for p in body_parameters],
                }
            )
        payload = {
            "messaging_product": "whatsapp",
            "to": clean_phone,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language_code},
                "components": components,
            },
        }
        return self._dispatch_graph_api(clean_phone, f"TEMPLATE:{template_name}", payload)

    def _dispatch_graph_api(
        self, clean_phone: str, msg_type: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        now = utc_now_iso()
        if not self.access_token or not self.phone_number_id:
            self.db.execute(
                """
                INSERT INTO whatsapp_messages (
                    direction, wa_message_id, phone_number, command_or_type,
                    payload_json, signature_valid, status, created_at
                ) VALUES ('OUTBOUND', '', ?, ?, ?, 1, 'NOT_CONFIGURED', ?)
                """,
                (clean_phone, msg_type, json.dumps(payload, ensure_ascii=False), now),
            )
            return {
                "ok": False,
                "status": "NOT_CONFIGURED",
                "error": "بيانات WhatsApp Cloud API غير مكتملة في متغيرات البيئة.",
            }

        url = f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/messages"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                resp_data = json.loads(resp.read().decode("utf-8"))
                wa_id = ""
                if isinstance(resp_data.get("messages"), list) and resp_data["messages"]:
                    wa_id = str(resp_data["messages"][0].get("id", ""))
                self.db.execute(
                    """
                    INSERT INTO whatsapp_messages (
                        direction, wa_message_id, phone_number, command_or_type,
                        payload_json, signature_valid, status, created_at
                    ) VALUES ('OUTBOUND', ?, ?, ?, ?, 1, 'SENT', ?)
                    """,
                    (wa_id, clean_phone, msg_type, json.dumps(payload, ensure_ascii=False), now),
                )
                return {"ok": True, "status": "SENT", "wa_message_id": wa_id}
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            self.db.execute(
                """
                INSERT INTO whatsapp_messages (
                    direction, wa_message_id, phone_number, command_or_type,
                    payload_json, signature_valid, status, created_at
                ) VALUES ('OUTBOUND', '', ?, ?, ?, 1, 'FAILED', ?)
                """,
                (clean_phone, msg_type, json.dumps({"error": err_body}, ensure_ascii=False), now),
            )
            return {"ok": False, "status": "FAILED", "error": err_body}
        except Exception as exc:
            return {"ok": False, "status": "FAILED", "error": str(exc)}

    def format_signal_alert(self, sig: dict[str, Any], lot_size: float | None = None) -> str:
        lot_text = f"{lot_size:.2f}" if lot_size is not None else "يحسب عند الموافقة"
        return (
            f"إشارة SMC BRAIN AI\n"
            f"المعرف: {sig['signal_id']}\n"
            f"الزوج: {sig['symbol']} ({sig['timeframe']})\n"
            f"الاتجاه: {sig['direction']}\n"
            f"الدخول: {sig['entry_price']}\n"
            f"SL: {sig['stop_loss']}\n"
            f"TP: {sig['take_profit']}\n"
            f"اللوت: {lot_text}\n"
            f"التقييم: {sig['score']}/100 (R:R {sig['risk_reward']})\n"
            f"السبب: {sig['reason_summary']}\n"
            f"للموافقة أرسل: APPROVE {sig['signal_id']}\n"
            f"للرفض أرسل: REJECT {sig['signal_id']}"
        )

    def broadcast_alert(self, message: str, template_name: str | None = None, params: list[str] | None = None) -> list[dict[str, Any]]:
        if not bool(self.db.get_config_value("whatsapp_notifications_enabled", True)):
            return []
        results = []
        for phone in sorted(self.allowed_numbers()):
            res = self.send_text_message(phone, message)
            if not res.get("ok") and template_name and params:
                res = self.send_template_message(phone, template_name, "ar", params)
            results.append({"phone": phone, **res})
        return results

    def process_webhook_payload(self, raw_body: bytes, signature_header: str) -> tuple[int, dict[str, Any]]:
        if not self.verify_signature(raw_body, signature_header):
            self.db.log_audit(
                "whatsapp_webhook",
                "WEBHOOK",
                "INVALID_WEBHOOK_SIGNATURE",
                "whatsapp",
                {"signature_present": bool(signature_header)},
                severity="CRITICAL",
            )
            return 403, {"ok": False, "error": "توقيع Webhook غير صالح."}

        try:
            data = json.loads(raw_body.decode("utf-8"))
        except json.JSONDecodeError:
            return 400, {"ok": False, "error": "JSON غير صالح."}

        allowed = self.allowed_numbers()
        responses: list[dict[str, Any]] = []

        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for msg in value.get("messages", []):
                    wa_msg_id = str(msg.get("id", ""))
                    sender = _normalize_phone(str(msg.get("from", "")))
                    text_body = str(msg.get("text", {}).get("body", "")).strip()

                    # Replay attack protection
                    if wa_msg_id:
                        dup = self.db.query_one(
                            "SELECT id FROM whatsapp_messages WHERE wa_message_id = ? AND direction = 'INBOUND'",
                            (wa_msg_id,),
                        )
                        if dup is not None:
                            responses.append({"wa_message_id": wa_msg_id, "status": "DUPLICATE_IGNORED"})
                            continue

                    if sender not in allowed:
                        self.db.execute(
                            """
                            INSERT INTO whatsapp_messages (
                                direction, wa_message_id, phone_number, command_or_type,
                                payload_json, signature_valid, status, created_at
                            ) VALUES ('INBOUND', ?, ?, ?, ?, 1, 'UNAUTHORIZED', ?)
                            """,
                            (wa_msg_id, sender, text_body, json.dumps(msg), utc_now_iso()),
                        )
                        self.db.log_audit(
                            sender, "WHATSAPP", "UNAUTHORIZED_WHATSAPP_COMMAND", text_body, {}, severity="CRITICAL"
                        )
                        responses.append({"from": sender, "status": "UNAUTHORIZED"})
                        continue

                    self.db.execute(
                        """
                        INSERT INTO whatsapp_messages (
                            direction, wa_message_id, phone_number, command_or_type,
                            payload_json, signature_valid, status, created_at
                        ) VALUES ('INBOUND', ?, ?, ?, ?, 1, 'PROCESSED', ?)
                        """,
                        (wa_msg_id, sender, text_body, json.dumps(msg), utc_now_iso()),
                    )
                    cmd_result = self._execute_command(sender, text_body)
                    responses.append({"from": sender, "command": text_body, "result": cmd_result})

        return 200, {"ok": True, "processed": responses}

    def _execute_command(self, sender: str, text_body: str) -> dict[str, Any]:
        normalized = " ".join(text_body.strip().split())
        upper = normalized.upper()

        if upper.startswith("APPROVE "):
            signal_id = normalized.split(" ", 1)[1].strip()
            res = self.executor.approve_and_execute_signal(
                signal_id=signal_id,
                actor=sender,
                source="WHATSAPP",
                idempotency_key=f"WA-APPROVE-{signal_id}",
            )
            reply = (
                f"تم تنفيذ الإشارة {signal_id} بنجاح (Order: {res.get('order_id')}, Lot: {res.get('lot_size')})."
                if res.get("ok")
                else f"تعذر تنفيذ الإشارة {signal_id}: {res.get('error')}"
            )
            self.send_text_message(sender, reply)
            return res

        if upper.startswith("REJECT "):
            signal_id = normalized.split(" ", 1)[1].strip()
            res = self.executor.reject_signal(signal_id=signal_id, actor=f"WA:{sender}")
            reply = (
                f"تم رفض الإشارة {signal_id}."
                if res.get("ok")
                else f"تعذر رفض الإشارة {signal_id}: {res.get('error')}"
            )
            self.send_text_message(sender, reply)
            return res

        if upper == "START":
            state = self.executor.risk_engine.get_daily_protection_state()
            if int(state["is_halted"]) == 1:
                reply = "النظام متوقف بسبب حد الخسارة اليومية. يجب إعادة الضبط من التطبيق أولاً."
                self.send_text_message(sender, reply)
                return {"ok": False, "error": reply}
            self.db.set_config_value("trading_mode", "AUTO_EXECUTION", f"WA:{sender}")
            self.db.log_audit(sender, "WHATSAPP", "MODE_START", "trading_mode", {"mode": "AUTO_EXECUTION"})
            self.send_text_message(sender, "تم تفعيل وضع التنفيذ التلقائي (AUTO EXECUTION).")
            return {"ok": True, "mode": "AUTO_EXECUTION"}

        if upper == "STOP":
            self.db.set_config_value("trading_mode", "MANUAL", f"WA:{sender}")
            self.db.log_audit(sender, "WHATSAPP", "MODE_STOP", "trading_mode", {"mode": "MANUAL"})
            self.send_text_message(sender, "تم إيقاف التنفيذ التلقائي والتحويل إلى الوضع اليدوي (MANUAL).")
            return {"ok": True, "mode": "MANUAL"}

        if upper == "STATUS":
            cfg = self.db.get_all_config()
            state = self.executor.risk_engine.get_daily_protection_state()
            mt5_conn = self.executor.is_mt5_connected()
            reply = (
                f"حالة SMC BRAIN AI:\n"
                f"الوضع: {cfg['trading_mode']} | بيئة: {'اختبار' if cfg['paper_test_mode'] else 'حقيقي'}\n"
                f"اتصال MT5: {'متصل' if mt5_conn else 'غير متصل'}\n"
                f"خسارة اليوم: ${state['total_daily_loss']:.2f} / ${cfg['daily_loss_limit_usd']:.2f}\n"
                f"حالة الحماية: {'متوقف إجبارياً' if state['is_halted'] else 'نشط'}"
            )
            self.send_text_message(sender, reply)
            return {"ok": True, "status_sent": True}

        if upper == "OPEN TRADES":
            is_test = 1 if bool(self.db.get_config_value("paper_test_mode", True)) else 0
            open_rows = self.db.query_all(
                "SELECT symbol, direction, lot_size, open_price, profit_usd, is_system_trade FROM trades WHERE status = 'OPEN' AND is_test_mode = ?",
                (is_test,),
            )
            if not open_rows:
                reply = "لا توجد صفقات مفتوحة حالياً."
            else:
                lines = ["الصفقات المفتوحة:"]
                for t in open_rows:
                    tag = "نظام" if t["is_system_trade"] else "يدوي"
                    lines.append(
                        f"- {t['symbol']} {t['direction']} ({t['lot_size']}) @ {t['open_price']} | PnL: ${t['profit_usd']:.2f} [{tag}]"
                    )
                reply = "\n".join(lines)
            self.send_text_message(sender, reply)
            return {"ok": True, "open_count": len(open_rows)}

        self.send_text_message(
            sender,
            "أمر غير معروف. الأوامر المدعومة: APPROVE <ID>, REJECT <ID>, START, STOP, STATUS, OPEN TRADES",
        )
        return {"ok": False, "error": "UNKNOWN_COMMAND"}
