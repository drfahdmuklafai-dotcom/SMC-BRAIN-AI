import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.core import SMCBrainApplication
from database.db import DatabaseManager
from risk_management.lot_calculator import BrokerSymbolSpec, calculate_lot_size
from risk_management.risk_engine import RiskEngine
from trade_execution.executor import TradeExecutor


class TestRiskAndExecution(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "test_smc.db")
        self.app = SMCBrainApplication(db_path=self.db_path)
        self.db = self.app.db
        self.risk = self.app.risk
        self.executor = self.app.executor

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_lot_calculation_and_broker_minimum_rejection(self) -> None:
        spec = BrokerSymbolSpec(
            symbol="EURUSD",
            digits=5,
            point=0.00001,
            tick_size=0.00001,
            tick_value=1.0,  # $1 per point per 1.0 lot ($10 per pip)
            contract_size=100000.0,
            volume_min=0.01,
            volume_max=50.0,
            volume_step=0.01,
            spread_points=10,
            stops_level=10,
        )
        # $5 risk with 25 pip SL (0.00250 = 250 ticks) -> loss/lot = $250 -> 5/250 = 0.02 lot
        ok_res = calculate_lot_size(5.0, 1.08500, 1.08250, spec)
        self.assertTrue(ok_res.approved)
        self.assertEqual(ok_res.lot_size, 0.02)
        self.assertEqual(ok_res.estimated_risk_usd, 5.0)

        # $1 risk with 25 pip SL -> raw 0.004 < volume_min 0.01 -> MUST REJECT, never raise risk!
        rej_res = calculate_lot_size(1.0, 1.08500, 1.08250, spec)
        self.assertFalse(rej_res.approved)
        self.assertEqual(rej_res.lot_size, 0.0)

    def test_multipliers_limits_and_max_consecutive_losses(self) -> None:
        self.db.set_config_value("multipliers_enabled", True, "test")
        self.db.set_config_value("multiplier_factor", 2.0, "test")
        self.db.set_config_value("risk_amount_usd", 5.0, "test")
        self.db.set_config_value("max_multiplier_steps", 2, "test")
        self.db.set_config_value("max_trade_amount_usd", 25.0, "test")
        self.db.set_config_value("max_consecutive_losses", 3, "test")
        self.db.set_config_value("daily_loss_limit_usd", 200.0, "test")

        # Initial step 0 -> $5
        r0, s0, err0 = self.risk.compute_trade_risk_usd()
        self.assertIsNone(err0)
        self.assertEqual((r0, s0), (5.0, 0))

        # 1 loss -> step 1 -> $10
        self.risk.record_trade_outcome(-5.0)
        r1, s1, err1 = self.risk.compute_trade_risk_usd()
        self.assertIsNone(err1)
        self.assertEqual((r1, s1), (10.0, 1))

        # 2nd loss -> step 2 -> $20
        self.risk.record_trade_outcome(-10.0)
        r2, s2, err2 = self.risk.compute_trade_risk_usd()
        self.assertIsNone(err2)
        self.assertEqual((r2, s2), (20.0, 2))

        # 3rd loss -> reaches max_consecutive_losses=3 -> blocked!
        self.risk.record_trade_outcome(-20.0)
        _, _, err3 = self.risk.compute_trade_risk_usd()
        self.assertIsNotNone(err3)

    def test_trade_count_caps_and_duplicate_prevention(self) -> None:
        self.db.set_config_value("trade_mode", "SINGLE", "test")
        self.db.set_config_value("daily_loss_limit_usd", 100.0, "test")

        res1 = self.executor.execute_order(
            symbol="EURUSD",
            direction="BUY",
            entry_price=1.08500,
            stop_loss=1.08250,
            take_profit=1.09000,
            idempotency_key="KEY-1",
        )
        self.assertTrue(res1["ok"])

        # Duplicate idempotency key rejected
        dup_res = self.executor.execute_order(
            symbol="GBPUSD",
            direction="BUY",
            entry_price=1.26500,
            stop_loss=1.26250,
            take_profit=1.27000,
            idempotency_key="KEY-1",
        )
        self.assertFalse(dup_res["ok"])

        # Second open trade blocked in SINGLE mode
        res2 = self.executor.execute_order(
            symbol="GBPUSD",
            direction="BUY",
            entry_price=1.26500,
            stop_loss=1.26250,
            take_profit=1.27000,
            idempotency_key="KEY-2",
        )
        self.assertFalse(res2["ok"])

    def test_daily_loss_includes_commission_swap_persists_restart_and_protects_manual(self) -> None:
        self.db.set_config_value("daily_loss_limit_usd", 20.0, "test")
        self.db.set_config_value("daily_loss_action", "HALT_AND_CLOSE_SYSTEM", "test")

        # Insert an existing MANUAL trade (is_system_trade = 0)
        self.db.execute(
            """
            INSERT INTO trades (
                trade_id, symbol, direction, lot_size, open_price, sl, tp,
                profit_usd, status, is_system_trade, is_test_mode, opened_at
            ) VALUES ('MAN-1', 'XAUUSD', 'BUY', 0.1, 2600.0, 2590.0, 2620.0, 15.0, 'OPEN', 0, 1, datetime('now'))
            """
        )

        res = self.executor.execute_order(
            symbol="EURUSD",
            direction="BUY",
            entry_price=1.08500,
            stop_loss=1.08250,
            take_profit=1.09000,
            idempotency_key="KEY-DL-1",
        )
        self.assertTrue(res["ok"])

        # Close with -16.0 profit + -2.5 commission + -2.0 swap = -20.5 net loss -> >= $20 limit!
        close_res = self.executor.close_trade(
            trade_id=res["trade_id"],
            close_price=1.08300,
            profit_usd=-16.0,
            commission=-2.5,
            swap=-2.0,
        )
        self.assertTrue(close_res["ok"])

        state = self.risk.get_daily_protection_state()
        self.assertEqual(state["is_halted"], 1)
        self.assertEqual(state["total_daily_loss"], 20.5)

        # Manual trade MUST remain untouched & unclosable by system
        manual_attempt = self.executor.close_trade("MAN-1", 2610.0, 100.0)
        self.assertFalse(manual_attempt["ok"])

        # Simulate Server Restart + Next Broker Day Rollover -> Halt MUST persist!
        restarted_db = DatabaseManager(db_path=self.db_path)
        restarted_risk = RiskEngine(restarted_db)
        tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
        persisted = restarted_risk.refresh_daily_pnl_and_check_limit(now_utc=tomorrow)
        self.assertEqual(persisted["is_halted"], 1)
        self.assertEqual(persisted["reset_required"], 1)

        # New order blocked while halted
        restarted_exec = TradeExecutor(restarted_db, restarted_risk)
        blocked = restarted_exec.execute_order("GBPUSD", "SELL", 1.26500, 1.26750, 1.26000)
        self.assertFalse(blocked["ok"])

        # Only explicit manual reset restores trading
        restarted_risk.manual_reset_daily_protection("admin", confirm=True)
        cleared = restarted_risk.get_daily_protection_state()
        self.assertEqual(cleared["is_halted"], 0)

    def test_mt5_disconnection_rejection_and_slippage(self) -> None:
        # Switch to LIVE mode without MT5 heartbeat -> MUST block order!
        self.db.set_config_value("paper_test_mode", False, "test")
        self.db.set_config_value("live_trading_enabled", True, "test")

        disconn_res = self.executor.execute_order("EURUSD", "BUY", 1.08500, 1.08250, 1.09000)
        self.assertFalse(disconn_res["ok"])

        # Connect MT5 EA via heartbeat
        status, _ = self.app.handle_request(
            "POST",
            "/api/mt5-bridge/heartbeat",
            headers={"X-MT5-Secret": "test_secret_1234567890"} if False else {},
        )
        self.assertEqual(status, 401)  # Secret not set yet

        self.db.set_config_value("mt5_bridge_secret_hash", __import__("backend.security", fromlist=["hash_password"]).hash_password("mt5_super_secret_key_123"), "test")
        hb_status, hb_body = self.app.handle_request(
            "POST",
            "/api/mt5-bridge/heartbeat",
            headers={"X-MT5-Secret": "mt5_super_secret_key_123"},
            raw_body=(
                b'{"account_login":"5001234","server_name":"Demo-Server","account_currency":"USD",'
                b'"balance":1000,"equity":1000,"is_demo":true,"symbols":[{"symbol":"EURUSD","digits":5,'
                b'"point":0.00001,"tick_size":0.00001,"tick_value":1.0,"contract_size":100000,'
                b'"volume_min":0.01,"volume_max":50,"volume_step":0.01,"spread_points":10,"stops_level":10}]}'
            ),
        )
        self.assertEqual(hb_status, 200)
        self.assertTrue(hb_body["ok"])

        # Queue live order
        live_ord = self.executor.execute_order("EURUSD", "BUY", 1.08500, 1.08250, 1.09000, idempotency_key="LIVE-1")
        self.assertTrue(live_ord["ok"])
        self.assertEqual(live_ord["status"], "QUEUED")

        # Report broker rejection (retcode 10018 market closed)
        rej_rep = self.executor.report_mt5_execution(
            {"order_id": live_ord["order_id"], "retcode": 10018, "message": "Market closed"}
        )
        self.assertFalse(rej_rep["ok"])
        self.assertEqual(rej_rep["status"], "REJECTED")

        # Queue second order and report fill with 35 points slippage (> max 20)
        live_ord2 = self.executor.execute_order("EURUSD", "BUY", 1.08500, 1.08250, 1.09000, idempotency_key="LIVE-2")
        fill_rep = self.executor.report_mt5_execution(
            {
                "order_id": live_ord2["order_id"],
                "retcode": 10009,
                "ticket": 990011,
                "deal_id": 880011,
                "executed_price": 1.08535,
                "message": "Done",
            }
        )
        self.assertTrue(fill_rep["ok"])
        self.assertTrue(fill_rep["slippage_warning"])
        self.assertEqual(fill_rep["slippage_points"], 35.0)


if __name__ == "__main__":
    unittest.main()
