"""
Trade Execution Engine:
- Enforces 3 mutually exclusive modes: MANUAL, AUTO_EXECUTION, AUTO_SIGNALS_WITH_APPROVAL
- Prevents duplicate orders via idempotency keys
- Queues validated orders for MT5 Expert Advisor pickup (or executes in isolated Paper Test Mode)
- Processes real execution reports from MT5 (ticket, deal_id, actual price, slippage, retcodes)
- Protects manual trades (never touches non-system trades)
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from database.db import DatabaseManager, utc_now_iso
from risk_management.lot_calculator import BrokerSymbolSpec
from risk_management.risk_engine import RiskEngine
from smc_engine.models import SMCSignal

VALID_TRADING_MODES = ("MANUAL", "AUTO_EXECUTION", "AUTO_SIGNALS_WITH_APPROVAL")


class TradeExecutor:
    def __init__(self, db: DatabaseManager, risk_engine: RiskEngine) -> None:
        self.db = db
        self.risk_engine = risk_engine

    def get_symbol_spec(self, symbol: str, is_test_mode: bool) -> BrokerSymbolSpec | None:
        row = self.db.query_one("SELECT * FROM mt5_symbols WHERE symbol = ?", (symbol,))
        bridge = self.db.query_one("SELECT * FROM mt5_bridge_state WHERE id = 1")
        if row is not None:
            return BrokerSymbolSpec(
                symbol=row["symbol"],
                digits=int(row["digits"]),
                point=float(row["point"]),
                tick_size=float(row["tick_size"]),
                tick_value=float(row["tick_value"]),
                contract_size=float(row["contract_size"]),
                volume_min=float(row["volume_min"]),
                volume_max=float(row["volume_max"]),
                volume_step=float(row["volume_step"]),
                spread_points=int(row["spread_points"]),
                stops_level=int(row["stops_level"]),
                account_currency=bridge["account_currency"] if bridge else "USD",
                currency_to_usd_rate=1.0,
            )
        if is_test_mode:
            # Standard test specification ONLY allowed in isolated Test Mode
            upper = symbol.upper()
            if "XAU" in upper:
                return BrokerSymbolSpec(
                    symbol=symbol,
                    digits=2,
                    point=0.01,
                    tick_size=0.01,
                    tick_value=1.0,
                    contract_size=100.0,
                    volume_min=0.01,
                    volume_max=50.0,
                    volume_step=0.01,
                    spread_points=20,
                    stops_level=10,
                )
            if "JPY" in upper:
                return BrokerSymbolSpec(
                    symbol=symbol,
                    digits=3,
                    point=0.001,
                    tick_size=0.001,
                    tick_value=0.67,
                    contract_size=100000.0,
                    volume_min=0.01,
                    volume_max=50.0,
                    volume_step=0.01,
                    spread_points=12,
                    stops_level=10,
                )
            return BrokerSymbolSpec(
                symbol=symbol,
                digits=5,
                point=0.00001,
                tick_size=0.00001,
                tick_value=1.0,
                contract_size=100000.0,
                volume_min=0.01,
                volume_max=50.0,
                volume_step=0.01,
                spread_points=10,
                stops_level=10,
            )
        # In LIVE trading, NEVER invent broker contract specifications!
        return None

    def is_mt5_connected(self, stale_seconds: int = 30) -> bool:
        bridge = self.db.query_one("SELECT * FROM mt5_bridge_state WHERE id = 1")
        if not bridge or int(bridge["connected"]) != 1 or not bridge["last_heartbeat_at"]:
            return False
        try:
            last = datetime.fromisoformat(bridge["last_heartbeat_at"])
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            age = (datetime.now(timezone.utc) - last).total_seconds()
            return age <= stale_seconds
        except ValueError:
            return False

    def save_signal(self, signal: SMCSignal) -> dict[str, Any]:
        cfg = self.db.get_all_config()
        ttl = int(cfg.get("signal_ttl_seconds", 900))
        is_test = 1 if bool(cfg.get("paper_test_mode", True)) else 0
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(seconds=ttl)).replace(microsecond=0).isoformat()

        self.db.execute(
            """
            INSERT INTO smc_signals (
                signal_id, symbol, timeframe, htf_timeframe, direction, status,
                entry_price, stop_loss, take_profit, sl_pips, risk_reward, score,
                reason_summary, concepts_json, mtf_alignment_json, is_test_mode,
                created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                signal.signal_id,
                signal.symbol,
                signal.timeframe,
                signal.htf_timeframe,
                signal.direction.value,
                signal.entry_price,
                signal.stop_loss,
                signal.take_profit,
                signal.sl_pips,
                signal.risk_reward,
                signal.score,
                signal.reason_summary,
                json.dumps(signal.concepts, ensure_ascii=False),
                json.dumps(signal.mtf_alignment, ensure_ascii=False),
                is_test,
                now.replace(microsecond=0).isoformat(),
                expires_at,
            ),
        )
        return self.db.query_one("SELECT * FROM smc_signals WHERE signal_id = ?", (signal.signal_id,))  # type: ignore

    def approve_and_execute_signal(
        self,
        signal_id: str,
        actor: str,
        source: str = "UI",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        sig = self.db.query_one("SELECT * FROM smc_signals WHERE signal_id = ?", (signal_id,))
        if sig is None:
            return {"ok": False, "error": "الإشارة غير موجودة."}

        # Expire check
        expires_dt = datetime.fromisoformat(sig["expires_at"])
        if expires_dt.tzinfo is None:
            expires_dt = expires_dt.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > expires_dt:
            self.db.execute(
                "UPDATE smc_signals SET status = 'EXPIRED' WHERE signal_id = ?",
                (signal_id,),
            )
            return {"ok": False, "error": "انتهت صلاحية الإشارة ولا يمكن تنفيذها."}

        if sig["status"] != "PENDING":
            return {"ok": False, "error": f"لا يمكن تنفيذ إشارة بحالة ({sig['status']})."}

        now_iso = utc_now_iso()
        self.db.execute(
            """
            UPDATE smc_signals
            SET status = 'APPROVED', approved_by = ?, approved_at = ?
            WHERE signal_id = ? AND status = 'PENDING'
            """,
            (f"{source}:{actor}", now_iso, signal_id),
        )
        return self.execute_order(
            symbol=sig["symbol"],
            direction=sig["direction"],
            entry_price=float(sig["entry_price"]),
            stop_loss=float(sig["stop_loss"]),
            take_profit=float(sig["take_profit"]),
            timeframe=sig["timeframe"],
            smc_pattern=sig["reason_summary"],
            signal_id=signal_id,
            idempotency_key=idempotency_key or f"SIGEXEC-{signal_id}",
            actor=actor,
        )

    def reject_signal(self, signal_id: str, actor: str, reason: str = "رفض المستخدم") -> dict[str, Any]:
        sig = self.db.query_one("SELECT * FROM smc_signals WHERE signal_id = ?", (signal_id,))
        if sig is None:
            return {"ok": False, "error": "الإشارة غير موجودة."}
        if sig["status"] not in ("PENDING", "APPROVED"):
            return {"ok": False, "error": f"لا يمكن رفض إشارة بحالة ({sig['status']})."}
        self.db.execute(
            "UPDATE smc_signals SET status = 'REJECTED', approved_by = ?, approved_at = ? WHERE signal_id = ?",
            (actor, utc_now_iso(), signal_id),
        )
        self.db.log_audit(actor, "USER", "SIGNAL_REJECTED", signal_id, {"reason": reason})
        return {"ok": True, "signal_id": signal_id, "status": "REJECTED"}

    def handle_new_signal_by_mode(self, signal: SMCSignal) -> dict[str, Any]:
        cfg = self.db.get_all_config()
        mode = cfg.get("trading_mode", "MANUAL")
        if mode not in VALID_TRADING_MODES:
            mode = "MANUAL"

        saved = self.save_signal(signal)
        if mode == "MANUAL":
            return {"mode": mode, "signal": saved, "execution": None, "action": "SIGNAL_ONLY"}
        if mode == "AUTO_SIGNALS_WITH_APPROVAL":
            return {"mode": mode, "signal": saved, "execution": None, "action": "AWAITING_APPROVAL"}
        # AUTO_EXECUTION mode
        exec_res = self.approve_and_execute_signal(
            signal_id=signal.signal_id,
            actor="auto_execution_engine",
            source="AUTO",
        )
        return {"mode": mode, "signal": saved, "execution": exec_res, "action": "AUTO_EXECUTED"}

    def execute_order(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        stop_loss: float,
        take_profit: float,
        timeframe: str = "M15",
        smc_pattern: str = "MANUAL",
        signal_id: str | None = None,
        idempotency_key: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        cfg = self.db.get_all_config()
        is_test = bool(cfg.get("paper_test_mode", True))
        idem_key = idempotency_key or f"ORD-{uuid.uuid4().hex[:12].upper()}"

        existing = self.db.query_one(
            "SELECT * FROM trade_orders WHERE idempotency_key = ?", (idem_key,)
        )
        if existing is not None:
            return {"ok": False, "error": "أمر مكرر: تم استلام نفس المعرف الفريد مسبقاً.", "order": existing}

        if not is_test and not self.is_mt5_connected():
            return {"ok": False, "error": "فشل التنفيذ: منصة MetaTrader 5 غير متصلة حالياً."}

        spec = self.get_symbol_spec(symbol, is_test_mode=is_test)
        if spec is None:
            return {
                "ok": False,
                "error": f"لا توجد مواصفات حقيقية للزوج {symbol} من جسر MT5. ارفض التنفيذ حمايةً للحساب.",
            }

        risk_check = self.risk_engine.evaluate_pre_trade(
            symbol=symbol,
            direction=direction,
            entry_price=entry_price,
            stop_loss=stop_loss,
            spec=spec,
            signal_id=signal_id,
        )
        if not risk_check.allowed or risk_check.lot_result is None:
            if signal_id:
                self.db.execute(
                    "UPDATE smc_signals SET status = 'FAILED' WHERE signal_id = ?",
                    (signal_id,),
                )
            self.db.log_audit(
                actor, "SYSTEM", "ORDER_BLOCKED_BY_RISK", symbol, {"reason": risk_check.reason}, severity="WARNING"
            )
            return {"ok": False, "error": risk_check.reason}

        order_id = f"ORD-{uuid.uuid4().hex[:10].upper()}"
        now_iso = utc_now_iso()
        lot = risk_check.lot_result.lot_size

        self.db.execute(
            """
            INSERT INTO trade_orders (
                order_id, idempotency_key, signal_id, symbol, direction,
                requested_lot, requested_price, sl, tp, risk_usd, multiplier_step,
                status, is_system_trade, is_test_mode, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'QUEUED', 1, ?, ?, ?)
            """,
            (
                order_id,
                idem_key,
                signal_id,
                symbol,
                direction,
                lot,
                entry_price,
                stop_loss,
                take_profit,
                risk_check.effective_risk_usd,
                risk_check.multiplier_step,
                1 if is_test else 0,
                now_iso,
                now_iso,
            ),
        )

        # In Paper Test Mode, fill immediately in isolated test ledger (clearly tagged is_test_mode=1)
        if is_test:
            trade_id = f"TRD-{uuid.uuid4().hex[:10].upper()}"
            with self.db.transaction() as conn:
                conn.execute(
                    """
                    UPDATE trade_orders
                    SET status = 'FILLED', executed_price = ?, slippage_points = 0.0,
                        broker_retcode = 10009, broker_message = 'PAPER_TEST_FILL', updated_at = ?
                    WHERE order_id = ?
                    """,
                    (entry_price, now_iso, order_id),
                )
                conn.execute(
                    """
                    INSERT INTO trades (
                        trade_id, mt5_ticket, order_id, signal_id, symbol, timeframe, direction,
                        lot_size, open_price, sl, tp, status, is_system_trade, is_test_mode,
                        smc_pattern, opened_at
                    ) VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', 1, 1, ?, ?)
                    """,
                    (
                        trade_id,
                        order_id,
                        signal_id,
                        symbol,
                        timeframe,
                        direction,
                        lot,
                        entry_price,
                        stop_loss,
                        take_profit,
                        smc_pattern,
                        now_iso,
                    ),
                )
                if signal_id:
                    conn.execute(
                        "UPDATE smc_signals SET status = 'EXECUTED' WHERE signal_id = ?",
                        (signal_id,),
                    )
            return {
                "ok": True,
                "mode": "TEST_MODE",
                "order_id": order_id,
                "trade_id": trade_id,
                "lot_size": lot,
                "risk_usd": risk_check.effective_risk_usd,
                "status": "FILLED",
            }

        # LIVE MT5 mode: stays QUEUED until MT5 EA polls, executes via CTrade, and sends confirmation!
        self.db.log_audit(
            actor,
            "SYSTEM",
            "ORDER_QUEUED_FOR_MT5",
            order_id,
            {"symbol": symbol, "direction": direction, "lot": lot, "risk_usd": risk_check.effective_risk_usd},
        )
        return {
            "ok": True,
            "mode": "LIVE_MT5",
            "order_id": order_id,
            "lot_size": lot,
            "risk_usd": risk_check.effective_risk_usd,
            "status": "QUEUED",
        }

    def fetch_pending_orders_for_mt5(self) -> list[dict[str, Any]]:
        """Called by MT5 EA to retrieve QUEUED live orders."""
        state = self.risk_engine.get_daily_protection_state()
        if int(state["is_halted"]) == 1:
            return []
        orders = self.db.query_all(
            """
            SELECT order_id, idempotency_key, signal_id, symbol, direction,
                   requested_lot, requested_price, sl, tp
            FROM trade_orders
            WHERE status = 'QUEUED' AND is_test_mode = 0
            ORDER BY created_at ASC
            """
        )
        now_iso = utc_now_iso()
        for o in orders:
            self.db.execute(
                "UPDATE trade_orders SET status = 'SENT_TO_MT5', updated_at = ? WHERE order_id = ? AND status = 'QUEUED'",
                (now_iso, o["order_id"]),
            )
        return orders

    def report_mt5_execution(self, payload: dict[str, Any]) -> dict[str, Any]:
        """
        Process verified execution result returned by the MQL5 Expert Advisor.
        Checks retcode, deal_id, ticket, actual executed price, and slippage threshold.
        """
        order_id = str(payload.get("order_id", ""))
        order = self.db.query_one("SELECT * FROM trade_orders WHERE order_id = ?", (order_id,))
        if order is None:
            return {"ok": False, "error": "الأمر غير موجود."}

        retcode = int(payload.get("retcode", 0))
        broker_msg = str(payload.get("message", ""))
        ticket = payload.get("ticket")
        deal_id = payload.get("deal_id")
        executed_price = payload.get("executed_price")
        now_iso = utc_now_iso()

        # MT5 official TRADE_RETCODE_DONE = 10009, TRADE_RETCODE_DONE_PARTIAL = 10010
        if retcode not in (10009, 10010) or not ticket or not deal_id:
            self.db.execute(
                """
                UPDATE trade_orders
                SET status = 'REJECTED', broker_retcode = ?, broker_message = ?, updated_at = ?
                WHERE order_id = ?
                """,
                (retcode, broker_msg or "Broker rejected execution", now_iso, order_id),
            )
            if order["signal_id"]:
                self.db.execute(
                    "UPDATE smc_signals SET status = 'FAILED' WHERE signal_id = ?",
                    (order["signal_id"],),
                )
            self.db.log_audit(
                "mt5_ea",
                "MT5",
                "ORDER_REJECTED_BY_BROKER",
                order_id,
                {"retcode": retcode, "message": broker_msg},
                severity="WARNING",
            )
            return {"ok": False, "status": "REJECTED", "retcode": retcode, "message": broker_msg}

        spec = self.get_symbol_spec(order["symbol"], is_test_mode=False)
        point = spec.point if spec else 0.0001
        req_price = float(order["requested_price"])
        exec_price = float(executed_price) if executed_price is not None else req_price
        slippage_points = round(abs(exec_price - req_price) / max(point, 1e-9), 2)

        cfg = self.db.get_all_config()
        max_slippage = float(cfg.get("max_slippage_points", 20))
        slippage_warning = slippage_points > max_slippage

        status = "PARTIAL" if retcode == 10010 else "FILLED"
        trade_id = f"TRD-{uuid.uuid4().hex[:10].upper()}"
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE trade_orders
                SET status = ?, mt5_ticket = ?, mt5_deal_id = ?, executed_price = ?,
                    slippage_points = ?, broker_retcode = ?, broker_message = ?, updated_at = ?
                WHERE order_id = ?
                """,
                (
                    status,
                    int(ticket),
                    int(deal_id),
                    exec_price,
                    slippage_points,
                    retcode,
                    broker_msg,
                    now_iso,
                    order_id,
                ),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO trades (
                    trade_id, mt5_ticket, order_id, signal_id, symbol, direction,
                    lot_size, open_price, sl, tp, status, is_system_trade, is_test_mode,
                    opened_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', 1, 0, ?)
                """,
                (
                    trade_id,
                    int(ticket),
                    order_id,
                    order["signal_id"],
                    order["symbol"],
                    order["direction"],
                    float(order["requested_lot"]),
                    exec_price,
                    float(order["sl"]),
                    float(order["tp"]),
                    now_iso,
                ),
            )
            if order["signal_id"]:
                conn.execute(
                    "UPDATE smc_signals SET status = 'EXECUTED' WHERE signal_id = ?",
                    (order["signal_id"],),
                )

        if slippage_warning:
            self.db.log_audit(
                "mt5_ea",
                "MT5",
                "SLIPPAGE_EXCEEDED",
                order_id,
                {
                    "requested_price": req_price,
                    "executed_price": exec_price,
                    "slippage_points": slippage_points,
                    "max_slippage_points": max_slippage,
                },
                severity="WARNING",
            )

        return {
            "ok": True,
            "status": status,
            "trade_id": trade_id,
            "mt5_ticket": int(ticket),
            "slippage_points": slippage_points,
            "slippage_warning": slippage_warning,
        }

    def close_trade(
        self,
        trade_id: str,
        close_price: float,
        profit_usd: float,
        commission: float = 0.0,
        swap: float = 0.0,
        win_loss_reason: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        trade = self.db.query_one("SELECT * FROM trades WHERE trade_id = ?", (trade_id,))
        if trade is None:
            return {"ok": False, "error": "الصفقة غير موجودة."}
        if trade["status"] != "OPEN":
            return {"ok": False, "error": "الصفقة مغلقة بالفعل."}
        if int(trade["is_system_trade"]) != 1:
            return {"ok": False, "error": "حماية الصفقات اليدوية: النظام لا يغلق صفقات لم يفتحها."}

        now_iso = utc_now_iso()
        self.db.execute(
            """
            UPDATE trades
            SET status = 'CLOSED', close_price = ?, profit_usd = ?, commission = ?,
                swap = ?, win_loss_reason = ?, closed_at = ?
            WHERE trade_id = ?
            """,
            (
                close_price,
                round(profit_usd, 2),
                round(commission, 2),
                round(swap, 2),
                win_loss_reason,
                now_iso,
                trade_id,
            ),
        )
        self.risk_engine.record_trade_outcome(profit_usd, commission, swap)
        self.db.log_audit(
            actor,
            "SYSTEM",
            "TRADE_CLOSED",
            trade_id,
            {"profit_usd": profit_usd, "commission": commission, "swap": swap},
        )
        return {"ok": True, "trade_id": trade_id, "status": "CLOSED", "profit_usd": profit_usd}

    def sync_mt5_positions(self, open_positions: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Sync real MT5 open positions (both system and manual trades).
        System trades are tagged is_system_trade=1 via magic/comment; manual trades are preserved as is_system_trade=0.
        """
        total_system_floating = 0.0
        for pos in open_positions:
            ticket = int(pos["ticket"])
            is_sys = 1 if bool(pos.get("is_system_trade", False)) else 0
            profit = float(pos.get("profit", 0.0))
            comm = float(pos.get("commission", 0.0))
            swap = float(pos.get("swap", 0.0))
            if is_sys:
                total_system_floating += profit + comm + swap

            existing = self.db.query_one("SELECT trade_id FROM trades WHERE mt5_ticket = ?", (ticket,))
            if existing is None:
                self.db.execute(
                    """
                    INSERT INTO trades (
                        trade_id, mt5_ticket, symbol, direction, lot_size, open_price,
                        sl, tp, commission, swap, profit_usd, status, is_system_trade,
                        is_test_mode, opened_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, 0, ?)
                    """,
                    (
                        f"MT5-{ticket}",
                        ticket,
                        str(pos["symbol"]),
                        str(pos["direction"]),
                        float(pos["volume"]),
                        float(pos["open_price"]),
                        float(pos.get("sl", 0.0)),
                        float(pos.get("tp", 0.0)),
                        comm,
                        swap,
                        profit,
                        is_sys,
                        str(pos.get("opened_at", utc_now_iso())),
                    ),
                )
            else:
                self.db.execute(
                    """
                    UPDATE trades
                    SET sl = ?, tp = ?, commission = ?, swap = ?, profit_usd = ?
                    WHERE mt5_ticket = ? AND status = 'OPEN'
                    """,
                    (
                        float(pos.get("sl", 0.0)),
                        float(pos.get("tp", 0.0)),
                        comm,
                        swap,
                        profit,
                        ticket,
                    ),
                )

        state = self.risk_engine.refresh_daily_pnl_and_check_limit(
            floating_pnl_system=total_system_floating
        )
        return {"synced": len(open_positions), "daily_protection": state}
