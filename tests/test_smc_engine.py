import unittest

from smc_engine.analyzer import SMCAnalyzer
from smc_engine.concepts import (
    calculate_premium_discount,
    detect_equal_highs_lows,
    detect_fair_value_gaps,
    detect_liquidity_sweeps,
    detect_market_structure,
    detect_order_blocks,
    detect_swing_points,
)
from smc_engine.models import Candle, TrendBias


def make_candle(ts: str, o: float, h: float, l: float, c: float) -> Candle:
    return Candle(timestamp=ts, open=o, high=h, low=l, close=c, volume=100.0)


class TestSMCEngine(unittest.TestCase):
    def test_bos_and_choch_detection(self) -> None:
        # Downtrend swings followed by a strong bullish CHoCH and bullish BOS
        prices = [
            (1.1000, 1.1010, 1.0990, 1.0995),
            (1.0995, 1.1000, 1.0980, 1.0982),
            (1.0982, 1.0985, 1.0960, 1.0965),  # swing low ~1.0960
            (1.0965, 1.0988, 1.0962, 1.0985),
            (1.0985, 1.0992, 1.0975, 1.0980),  # swing high ~1.0992
            (1.0980, 1.0982, 1.0950, 1.0955),
            (1.0955, 1.0958, 1.0935, 1.0940),  # lower low ~1.0935
            (1.0940, 1.0970, 1.0938, 1.0968),
            (1.0968, 1.0974, 1.0955, 1.0958),  # lower high ~1.0974
            (1.0958, 1.0960, 1.0920, 1.0925),
            (1.0925, 1.0930, 1.0910, 1.0928),  # swing low ~1.0910
            (1.0928, 1.0965, 1.0926, 1.0960),
            (1.0960, 1.0985, 1.0958, 1.0982),  # closes > 1.0974 -> CHoCH BULLISH
            (1.0982, 1.0995, 1.0978, 1.0990),
            (1.0990, 1.1015, 1.0988, 1.1010),  # closes > 1.0992 -> BOS BULLISH
        ]
        candles = [make_candle(f"2026-01-01T00:{i:02d}:00", *p) for i, p in enumerate(prices)]
        swings = detect_swing_points(candles, left=1, right=1)
        bias, events = detect_market_structure(candles, swings)

        self.assertEqual(bias, TrendBias.BULLISH)
        ev_types = [e.event_type for e in events]
        self.assertIn("CHOCH", ev_types)
        self.assertIn("BOS", ev_types)

    def test_liquidity_eqh_eql_and_sweep(self) -> None:
        prices = [
            (1.0800, 1.0820, 1.0790, 1.0815),
            (1.0815, 1.0850, 1.0810, 1.0820),  # Swing high 1.0850
            (1.0820, 1.0825, 1.0795, 1.0800),
            (1.0800, 1.0810, 1.0785, 1.0795),  # Swing low 1.0785
            (1.0795, 1.0849, 1.0792, 1.0825),  # Equal High ~1.08495
            (1.0825, 1.0830, 1.0790, 1.0800),
            (1.0800, 1.0862, 1.0798, 1.0810),  # Sweeps above 1.0850 and closes below!
        ]
        candles = [make_candle(f"2026-01-01T01:{i:02d}:00", *p) for i, p in enumerate(prices)]
        swings = detect_swing_points(candles, left=1, right=1)
        eq = detect_equal_highs_lows(candles, swings, tolerance=0.0005)
        self.assertTrue(any(l.kind == "EQH" for l in eq))
        sweeps = detect_liquidity_sweeps(candles, swings, eq)
        self.assertTrue(any(sw.direction == "BUY_SIDE_SWEEP" for sw in sweeps))

    def test_order_block_fvg_and_premium_discount(self) -> None:
        prices = [
            (1.0850, 1.0860, 1.0840, 1.0845),
            (1.0845, 1.0870, 1.0842, 1.0868),  # Swing high 1.0870
            (1.0868, 1.0869, 1.0835, 1.0840),
            (1.0840, 1.0842, 1.0810, 1.0815),  # Bearish OB candle before impulse
            (1.0815, 1.0885, 1.0814, 1.0880),  # Strong displacement breaking 1.0870 (BOS)
            (1.0880, 1.0910, 1.0860, 1.0905),  # FVG between candle[3].high (1.0842) and candle[5].low (1.0860)
            (1.0905, 1.0912, 1.0890, 1.0895),
        ]
        candles = [make_candle(f"2026-01-01T02:{i:02d}:00", *p) for i, p in enumerate(prices)]
        swings = detect_swing_points(candles, left=1, right=1)
        _, events = detect_market_structure(candles, swings)
        obs = detect_order_blocks(candles, events)
        fvgs = detect_fair_value_gaps(candles, min_gap_size=0.0002)
        pd = calculate_premium_discount(candles, swings)

        self.assertTrue(any(ob.direction == "BULLISH" for ob in obs))
        self.assertTrue(any(f.direction == "BULLISH" and not f.mitigated for f in fvgs))
        self.assertIsNotNone(pd)

    def test_no_trade_on_unconfirmed_single_signal(self) -> None:
        # Flat sideways candles -> must NOT generate a trade signal
        candles = [
            make_candle(f"2026-01-01T03:{i:02d}:00", 1.0800, 1.0805, 1.0795, 1.0801)
            for i in range(30)
        ]
        analyzer = SMCAnalyzer()
        sig, _ = analyzer.evaluate_setup("EURUSD", candles, candles)
        self.assertIsNone(sig)


if __name__ == "__main__":
    unittest.main()
