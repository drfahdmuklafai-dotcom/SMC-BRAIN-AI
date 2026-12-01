"""
Risk Management Engine:
- Mutually exclusive Single Trade vs Multiple Trades (2, 3, 5, 10)
- Controlled Multiplier Engine (OFF / ON with 1.5x, 2x, 3x, max steps, max trade USD, max consecutive losses, max exposure)
- Broker-day-anchored Daily Loss Protection with closed + floating + commission + swap tracking
- Persistent permanent halt state across restarts until explicit manual reset
- Strict protection of manual (non-system) trades
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from database.db import DatabaseManager, broker_day_start_iso, utc_now_iso
from risk_management.lot_calculator import BrokerSymbolSpec, LotCalculationResult, calculate_lot_size

ALLOWED_MULTIPLIERS = (1.5, 2.0, 3.0)
ALLOWED_MULTI_TRADE_COUNTS = (2, 3, 5, 10)


@dataclass
class RiskCheckResult:
    allowed: bool
    effective_risk_usd: float
    multiplier_step: int
    lot_result: LotCalculationResult | None
    reason: str


class RiskEngine:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_daily_protection_state(self) -> dict[str, Any]:
        row = self.db.query_one("SELECT * FROM daily_protection_state WHERE id = 1")
        assert row is not None
        return row

    def compute_trade_risk_usd(self) -> tuple[float, int, str | None]:
        """
        Compute the USD risk for the next trade considering multipliers and hard limits.
        Returns (effective_risk_usd, multiplier_step, blocking_reason_or_None).
        """
        cfg = self.db.get_all_config()
        state = self.get_daily_protection_state()

        base_risk = float(cfg.get("risk_amount_usd", 5.0))
        if base_risk <= 0:
            return 0.0, 0, "مبلغ الصفقة الأساسي غير صالح."

        if not bool(cfg.get("multipliers_enabled", False)):
            if base_risk > float(cfg.get("max_trade_amount_usd", 25.0)):
                return 0.0, 0, "مبلغ الصفقة يتجاوز الحد الأقصى للصفقة الواحدة."
            return round(base_risk, 2), 0, None

        factor = float(cfg.get("multiplier_factor", 2.0))
        if factor not in ALLOWED_MULTIPLIERS:
            return 0.0, 0, f"معامل المضاعفة ({factor}) غير مسموح به."

        max_steps = int(cfg.get("max_multiplier_steps", 3))
        max_trade_usd = float(cfg.get("max_trade_amount_usd", 25.0))
        max_consec_losses = int(cfg.get("max_consecutive_losses", 3))

        consec_losses = int(state["consecutive_losses"])
        step = int(state["current_multiplier_step"])

        if consec_losses >= max_consec_losses:
            return (
                0.0,
                step,
                f"تم بلوغ الحد الأقصى للخسائر المتتالية ({consec_losses}/{max_consec_losses}).",
            )

        if step > max_steps:
            return (
                0.0,
                step,
                f"تم بلوغ الحد الأقصى لخطوات المضاعفة ({step}/{max_steps}).",
            )

        multiplied = round(base_risk * (factor ** step), 2)
        if multiplied > max_trade_usd:
            return (
                0.0,
                step,
                f"مبلغ المضاعفة المحسوب (${multiplied:.2f}) يتجاوز الحد الأقصى للصفقة (${max_trade_usd:.2f}).",
            )

        return multiplied, step, None

    def refresh_daily_pnl_and_check_limit(
        self,
        floating_pnl_system: float | None = None,
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """
        Recalculate daily loss using:
        - Closed system trades since broker day start (profit + commission + swap)
        - Open floating PnL + open commissions + open swaps
        If limit reached -> permanent halt until manual user reset.
        Note: Crossing into a new broker day NEVER clears an existing halt!
        """
        cfg = self.db.get_all_config()
        state = self.get_daily_protection_state()
        offset_hours = int(cfg.get("broker_utc_offset_hours", 2))
        current_day_start = broker_day_start_iso(offset_hours, now_utc=now_utc)
        is_test = 1 if bool(cfg.get("paper_test_mode", True)) else 0

        # If already halted, keep permanent halt active (Rule 8.5 & 8.6)!
        if int(state["is_halted"]) == 1:
            return state

        # Roll over broker_day_start ONLY when NOT halted
        if state["broker_day_start"] != current_day_start:
            self.db.execute(
                """
                UPDATE daily_protection_state
                SET broker_day_start = ?, realized_pnl_today = 0.0, floating_pnl = 0.0,
                    commission_today = 0.0, swap_today = 0.0, total_daily_loss = 0.0
                WHERE id = 1
                """,
                (current_day_start,),
            )

        closed_rows = self.db.query_all(
            """
            SELECT profit_usd, commission, swap
            FROM trades
            WHERE status = 'CLOSED' AND is_system_trade = 1 AND is_test_mode = ? AND closed_at >= ?
            """,
            (is_test, current_day_start),
        )
        open_rows = self.db.query_all(
            """
            SELECT profit_usd, commission, swap
            FROM trades
            WHERE status = 'OPEN' AND is_system_trade = 1 AND is_test_mode = ?
            """,
            (is_test,),
        )

        realized_profit = sum(float(r["profit_usd"]) for r in closed_rows)
        closed_comm = sum(float(r["commission"]) for r in closed_rows)
        closed_swap = sum(float(r["swap"]) for r in closed_rows)

        if floating_pnl_system is not None:
            floating_profit = float(floating_pnl_system)
        else:
            floating_profit = sum(float(r["profit_usd"]) for r in open_rows)

        open_comm = sum(float(r["commission"]) for r in open_rows)
        open_swap = sum(float(r["swap"]) for r in open_rows)

        total_commission = round(closed_comm + open_comm, 2)
        total_swap = round(closed_swap + open_swap, 2)
        net_daily_pnl = realized_profit + floating_profit + total_commission + total_swap
        total_daily_loss = round(max(0.0, -net_daily_pnl), 2)

        limit_usd = float(cfg.get("daily_loss_limit_usd", 20.0))
        if total_daily_loss >= limit_usd and limit_usd > 0:
            reason = (
                f"تم بلوغ حد الخسارة اليومية (${total_daily_loss:.2f} / ${limit_usd:.2f}). "
                "تم إيقاف التداول إجبارياً حتى إعادة الضبط اليدوية من المستخدم."
            )
            now_iso = utc_now_iso()
            with self.db.transaction() as conn:
                conn.execute(
                    """
                    UPDATE daily_protection_state
                    SET is_halted = 1, halt_reason = ?, halted_at = ?,
                        realized_pnl_today = ?, floating_pnl = ?,
                        commission_today = ?, swap_today = ?,
                        total_daily_loss = ?, reset_required = 1
                    WHERE id = 1
                    """,
                    (
                        reason,
                        now_iso,
                        round(realized_profit, 2),
                        round(floating_profit, 2),
                        total_commission,
                        total_swap,
                        total_daily_loss,
                    ),
                )
                # Cancel pending system signals and queued orders
                conn.execute(
                    """
                    UPDATE smc_signals
                    SET status = 'CANCELLED'
                    WHERE status IN ('PENDING', 'APPROVED')
                    """
                )
                conn.execute(
                    """
                    UPDATE trade_orders
                    SET status = 'CANCELLED', updated_at = ?
                    WHERE status IN ('QUEUED', 'SENT_TO_MT5') AND is_system_trade = 1
                    """,
                    (now_iso,),
                )
            self.db.log_audit(
                actor="risk_engine",
                actor_type="SYSTEM",
                action="DAILY_LOSS_HALT_TRIGGERED",
                resource="daily_protection_state",
                details={
                    "total_daily_loss": total_daily_loss,
                    "limit_usd": limit_usd,
                    "action": cfg.get("daily_loss_action", "HALT_NEW_ONLY"),
                },
                severity="CRITICAL",
            )
        else:
            self.db.execute(
                """
                UPDATE daily_protection_state
                SET realized_pnl_today = ?, floating_pnl = ?,
                    commission_today = ?, swap_today = ?,
                    total_daily_loss = ?
                WHERE id = 1
                """,
                (
                    round(realized_profit, 2),
                    round(floating_profit, 2),
                    total_commission,
                    total_swap,
                    total_daily_loss,
                ),
            )

        return self.get_daily_protection_state()

    def manual_reset_daily_protection(self, actor: str, confirm: bool) -> dict[str, Any]:
        if not confirm:
            raise ValueError("يجب تأكيد إعادة ضبط الحماية اليومية يدوياً من المستخدم.")
        cfg = self.db.get_all_config()
        offset_hours = int(cfg.get("broker_utc_offset_hours", 2))
        now_iso = utc_now_iso()
        new_day = broker_day_start_iso(offset_hours)
        self.db.execute(
            """
            UPDATE daily_protection_state
            SET is_halted = 0, halt_reason = '', halted_at = NULL,
                broker_day_start = ?, realized_pnl_today = 0.0, floating_pnl = 0.0,
                commission_today = 0.0, swap_today = 0.0, total_daily_loss = 0.0,
                consecutive_losses = 0, current_multiplier_step = 0,
                reset_required = 0, last_reset_at = ?, last_reset_by = ?
            WHERE id = 1
            """,
            (new_day, now_iso, actor),
        )
        self.db.log_audit(
            actor=actor,
            actor_type="USER",
            action="DAILY_LOSS_MANUAL_RESET",
            resource="daily_protection_state",
            details={"reset_at": now_iso},
            severity="WARNING",
        )
        return self.get_daily_protection_state()

    def record_trade_outcome(self, profit_usd: float, commission: float = 0.0, swap: float = 0.0) -> None:
        """Update consecutive losses & multiplier step after a system trade closes."""
        net = profit_usd + commission + swap
        cfg = self.db.get_all_config()
        state = self.get_daily_protection_state()
        mult_on = bool(cfg.get("multipliers_enabled", False))
        max_steps = int(cfg.get("max_multiplier_steps", 3))

        if net < 0:
            consec = int(state["consecutive_losses"]) + 1
            next_step = min(int(state["current_multiplier_step"]) + 1, max_steps + 1) if mult_on else 0
        else:
            consec = 0
            next_step = 0

        self.db.execute(
            """
            UPDATE daily_protection_state
            SET consecutive_losses = ?, current_multiplier_step = ?
            WHERE id = 1
            """,
            (consec, next_step),
        )
        self.refresh_daily_pnl_and_check_limit()

    def evaluate_pre_trade(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        stop_loss: float,
        spec: BrokerSymbolSpec,
        signal_id: str | None = None,
    ) -> RiskCheckResult:
        """Full pre-trade risk gate before any order can be dispatched."""
        state = self.refresh_daily_pnl_and_check_limit()
        if int(state["is_halted"]) == 1:
            return RiskCheckResult(
                allowed=False,
                effective_risk_usd=0.0,
                multiplier_step=int(state["current_multiplier_step"]),
                lot_result=None,
                reason=state["halt_reason"] or "النظام متوقف بسبب حماية الخسارة اليومية.",
            )

        cfg = self.db.get_all_config()
        is_test = 1 if bool(cfg.get("paper_test_mode", True)) else 0

        # Check live vs test guard
        if not bool(cfg.get("paper_test_mode", True)) and not bool(cfg.get("live_trading_enabled", False)):
            return RiskCheckResult(
                allowed=False,
                effective_risk_usd=0.0,
                multiplier_step=0,
                lot_result=None,
                reason="التداول الحقيقي معطّل أمنياً. يجب تفعيله يدوياً من الإعدادات.",
            )

        # Check spread limit
        max_spread = int(cfg.get("max_spread_points", 35))
        if spec.spread_points > max_spread:
            return RiskCheckResult(
                allowed=False,
                effective_risk_usd=0.0,
                multiplier_step=0,
                lot_result=None,
                reason=f"السبريد الحالي ({spec.spread_points} نقطة) يتجاوز الحد الأقصى ({max_spread}).",
            )

        # Check trade count (Single vs Multiple)
        trade_mode = cfg.get("trade_mode", "SINGLE")
        max_open = 1 if trade_mode == "SINGLE" else int(cfg.get("max_open_trades", 2))
        open_trades = self.db.query_all(
            """
            SELECT trade_id, symbol, direction, signal_id
            FROM trades
            WHERE status = 'OPEN' AND is_system_trade = 1 AND is_test_mode = ?
            """,
            (is_test,),
        )
        if len(open_trades) >= max_open:
            return RiskCheckResult(
                allowed=False,
                effective_risk_usd=0.0,
                multiplier_step=0,
                lot_result=None,
                reason=f"تم بلوغ الحد الأقصى للصفقات المفتوحة ({len(open_trades)}/{max_open}).",
            )

        # Prevent duplicate symbol+direction or duplicate signal_id
        for t in open_trades:
            if t["symbol"] == symbol and t["direction"] == direction:
                return RiskCheckResult(
                    allowed=False,
                    effective_risk_usd=0.0,
                    multiplier_step=0,
                    lot_result=None,
                    reason=f"يوجد بالفعل صفقة مفتوحة على {symbol} بنفس الاتجاه ({direction}).",
                )
        if signal_id:
            dup = self.db.query_one(
                "SELECT order_id FROM trade_orders WHERE signal_id = ? AND status IN ('QUEUED', 'SENT_TO_MT5', 'FILLED')",
                (signal_id,),
            )
            if dup is not None:
                return RiskCheckResult(
                    allowed=False,
                    effective_risk_usd=0.0,
                    multiplier_step=0,
                    lot_result=None,
                    reason="تم تنفيذ هذه الإشارة مسبقاً (منع تكرار الأوامر).",
                )

        # Compute USD risk with multiplier limits
        risk_usd, step, block_reason = self.compute_trade_risk_usd()
        if block_reason is not None:
            return RiskCheckResult(
                allowed=False,
                effective_risk_usd=0.0,
                multiplier_step=step,
                lot_result=None,
                reason=block_reason,
            )

        # Check total exposure across open system orders + proposed trade
        exposure_row = self.db.query_one(
            """
            SELECT COALESCE(SUM(o.risk_usd), 0.0) AS total_risk
            FROM trades t
            JOIN trade_orders o ON t.order_id = o.order_id
            WHERE t.status = 'OPEN' AND t.is_system_trade = 1 AND t.is_test_mode = ?
            """,
            (is_test,),
        )
        current_exposure = float(exposure_row["total_risk"]) if exposure_row else 0.0
        max_exposure = float(cfg.get("max_total_exposure_usd", 50.0))
        if round(current_exposure + risk_usd, 2) > max_exposure:
            return RiskCheckResult(
                allowed=False,
                effective_risk_usd=0.0,
                multiplier_step=step,
                lot_result=None,
                reason=(
                    f"إجمالي التعرض (${current_exposure + risk_usd:.2f}) يتجاوز الحد الأقصى "
                    f"(${max_exposure:.2f})."
                ),
            )

        lot_res = calculate_lot_size(risk_usd, entry_price, stop_loss, spec)
        if not lot_res.approved:
            return RiskCheckResult(
                allowed=False,
                effective_risk_usd=risk_usd,
                multiplier_step=step,
                lot_result=lot_res,
                reason=lot_res.reason,
            )

        return RiskCheckResult(
            allowed=True,
            effective_risk_usd=lot_res.estimated_risk_usd,
            multiplier_step=step,
            lot_result=lot_res,
            reason="تم اجتياز جميع فحوصات إدارة المخاطر بنجاح.",
        )
