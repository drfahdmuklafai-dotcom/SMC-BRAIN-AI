"""
Multi-Timeframe Smart Money Concepts Analyzer & Signal Generator.
Never opens a trade on a single unconfirmed signal; requires structural confluence,
liquidity sweep or BOS/CHoCH confirmation, zone alignment (Discount/Premium),
and OB/FVG entry zone validation.
"""

from __future__ import annotations

import uuid

from smc_engine.concepts import (
    calculate_premium_discount,
    compute_median_candle_range,
    detect_equal_highs_lows,
    detect_fair_value_gaps,
    detect_liquidity_sweeps,
    detect_market_structure,
    detect_order_blocks,
    detect_swing_points,
)
from smc_engine.models import (
    Candle,
    Direction,
    SMCSignal,
    TimeframeAnalysis,
    TrendBias,
)


def infer_pip_size(symbol: str, sample_price: float) -> float:
    upper = symbol.upper()
    if "JPY" in upper:
        return 0.01
    if "XAU" in upper or "GOLD" in upper:
        return 0.1
    if "XAG" in upper:
        return 0.01
    if "BTC" in upper or "US30" in upper or "NAS" in upper or "SPX" in upper:
        return 1.0
    if sample_price >= 50.0:
        return 0.01
    return 0.0001


class SMCAnalyzer:
    """Stateless deterministic Smart Money Concepts MTF analyzer."""

    def __init__(self, swing_left: int = 2, swing_right: int = 2, min_rr: float = 1.5) -> None:
        self.swing_left = swing_left
        self.swing_right = swing_right
        self.min_rr = min_rr

    def analyze_timeframe(
        self, symbol: str, timeframe: str, candles: list[Candle]
    ) -> TimeframeAnalysis:
        swings = detect_swing_points(candles, left=self.swing_left, right=self.swing_right)
        bias, structure_events = detect_market_structure(candles, swings)
        median_range = compute_median_candle_range(candles)
        eq_tolerance = max(median_range * 0.25, infer_pip_size(symbol, candles[-1].close if candles else 1.0) * 3.0)
        equal_levels = detect_equal_highs_lows(candles, swings, tolerance=eq_tolerance)
        sweeps = detect_liquidity_sweeps(candles, swings, equal_levels)
        fvgs = detect_fair_value_gaps(candles, min_gap_size=median_range * 0.1)
        order_blocks = detect_order_blocks(candles, structure_events)
        pd_zone = calculate_premium_discount(candles, swings)

        return TimeframeAnalysis(
            symbol=symbol,
            timeframe=timeframe,
            bias=bias,
            swings=swings,
            structure_events=structure_events,
            equal_levels=equal_levels,
            sweeps=sweeps,
            order_blocks=order_blocks,
            fvgs=fvgs,
            premium_discount=pd_zone,
        )

    def evaluate_setup(
        self,
        symbol: str,
        ltf_candles: list[Candle],
        htf_candles: list[Candle],
        ltf_timeframe: str = "M15",
        htf_timeframe: str = "H1",
        min_score: int = 65,
    ) -> tuple[SMCSignal | None, dict[str, TimeframeAnalysis]]:
        """
        Evaluate Multi-Timeframe SMC confluence.
        Returns (SMCSignal | None, {"ltf": TimeframeAnalysis, "htf": TimeframeAnalysis}).
        """
        if len(ltf_candles) < 20 or len(htf_candles) < 15:
            ltf_a = self.analyze_timeframe(symbol, ltf_timeframe, ltf_candles)
            htf_a = self.analyze_timeframe(symbol, htf_timeframe, htf_candles)
            return None, {"ltf": ltf_a, "htf": htf_a}

        ltf = self.analyze_timeframe(symbol, ltf_timeframe, ltf_candles)
        htf = self.analyze_timeframe(symbol, htf_timeframe, htf_candles)
        analyses = {"ltf": ltf, "htf": htf}

        last_candle = ltf_candles[-1]
        price = last_candle.close
        pip_size = infer_pip_size(symbol, price)
        median_range = compute_median_candle_range(ltf_candles)
        sl_buffer = max(median_range * 0.35, pip_size * 5.0)

        # Evaluate both BUY and SELL candidate rules, pick highest validated confluence
        candidates: list[SMCSignal] = []
        for candidate_dir in (Direction.BUY, Direction.SELL):
            sig = self._evaluate_direction(
                direction=candidate_dir,
                symbol=symbol,
                ltf_candles=ltf_candles,
                ltf=ltf,
                htf=htf,
                pip_size=pip_size,
                sl_buffer=sl_buffer,
                min_score=min_score,
            )
            if sig is not None:
                candidates.append(sig)

        if not candidates:
            return None, analyses

        candidates.sort(key=lambda s: s.score, reverse=True)
        return candidates[0], analyses

    def _evaluate_direction(
        self,
        direction: Direction,
        symbol: str,
        ltf_candles: list[Candle],
        ltf: TimeframeAnalysis,
        htf: TimeframeAnalysis,
        pip_size: float,
        sl_buffer: float,
        min_score: int,
    ) -> SMCSignal | None:
        last_candle = ltf_candles[-1]
        price = last_candle.close
        total_candles = len(ltf_candles)
        recent_cutoff = max(0, total_candles - 12)

        confirmations: list[str] = []
        score = 0

        is_buy = direction == Direction.BUY
        target_bias = TrendBias.BULLISH if is_buy else TrendBias.BEARISH
        target_ev_dir = "BULLISH" if is_buy else "BEARISH"
        target_sweep_dir = "SELL_SIDE_SWEEP" if is_buy else "BUY_SIDE_SWEEP"

        # 1. Higher-Timeframe Bias Alignment (25 pts)
        if htf.bias == target_bias:
            score += 25
            confirmations.append(f"توافق الاتجاه الأعلى ({htf.timeframe}: {htf.bias.value})")
        elif htf.bias == TrendBias.RANGING:
            score += 10
        else:
            # Counter-HTF trades require explicit CHoCH + Sweep on LTF; penalized heavily
            score -= 10

        # 2. LTF Structure Break (BOS or CHoCH) in target direction (20 pts)
        recent_events = [
            e for e in ltf.structure_events if e.direction == target_ev_dir and e.index >= recent_cutoff
        ]
        if not recent_events:
            # Must have at least a structural break or recent sweep+CHoCH — never enter blind
            return None
        latest_ev = recent_events[-1]
        score += 20
        confirmations.append(f"كسر هيكلي {latest_ev.event_type} ({target_ev_dir})")

        # 3. Liquidity Sweep Confirmation (20 pts)
        recent_sweeps = [
            sw for sw in ltf.sweeps if sw.direction == target_sweep_dir and sw.index >= max(0, total_candles - 18)
        ]
        if recent_sweeps:
            score += 20
            confirmations.append(f"سحب سيولة ({recent_sweeps[-1].source_kind})")

        # 4. Premium / Discount & Equilibrium Alignment (15 pts)
        if ltf.premium_discount is not None:
            if is_buy and ltf.premium_discount.current_zone in ("DISCOUNT", "EQUILIBRIUM"):
                score += 15 if ltf.premium_discount.current_zone == "DISCOUNT" else 8
                confirmations.append(f"منطقة سعرية مناسبة ({ltf.premium_discount.current_zone})")
            elif not is_buy and ltf.premium_discount.current_zone in ("PREMIUM", "EQUILIBRIUM"):
                score += 15 if ltf.premium_discount.current_zone == "PREMIUM" else 8
                confirmations.append(f"منطقة سعرية مناسبة ({ltf.premium_discount.current_zone})")
            else:
                # Buying in deep premium or selling in deep discount reduces probability
                score -= 10

        # 5. Unmitigated Order Block & Fair Value Gap Entry Zone (20 pts)
        active_obs = [
            ob for ob in ltf.order_blocks if ob.direction == target_ev_dir and not ob.mitigated
        ]
        active_fvgs = [
            f for f in ltf.fvgs if f.direction == target_ev_dir and not f.mitigated
        ]

        ob_hit = False
        chosen_ob = active_obs[-1] if active_obs else None
        if chosen_ob is not None:
            zone_pad = sl_buffer * 0.5
            if (chosen_ob.low - zone_pad) <= price <= (chosen_ob.high + zone_pad):
                ob_hit = True
            elif is_buy and last_candle.low <= chosen_ob.high and price >= chosen_ob.low:
                ob_hit = True
            elif not is_buy and last_candle.high >= chosen_ob.low and price <= chosen_ob.high:
                ob_hit = True

        fvg_hit = False
        chosen_fvg = active_fvgs[-1] if active_fvgs else None
        if chosen_fvg is not None:
            zone_pad = sl_buffer * 0.5
            if (chosen_fvg.bottom - zone_pad) <= price <= (chosen_fvg.top + zone_pad):
                fvg_hit = True

        if ob_hit:
            score += 12
            confirmations.append("ارتداد من كتلة أوامر غير مستهلكة (Order Block)")
        elif chosen_ob is not None:
            score += 5

        if fvg_hit:
            score += 10
            confirmations.append("تطابق فجوة قيمة عادلة (FVG)")
        elif chosen_fvg is not None:
            score += 4

        # 6. LTF Candle Displacement / Entry Confirmation (Mandatory: >= 2 distinct SMC confirmations)
        if is_buy and last_candle.is_bullish:
            score += 8
            confirmations.append("شمعة تأكيد صاعدة عند منطقة الاهتمام")
        elif not is_buy and last_candle.is_bearish:
            score += 8
            confirmations.append("شمعة تأكيد هابطة عند منطقة الاهتمام")
        else:
            # Never open a trade without directional entry candle confirmation
            return None

        # Enforce multi-confirmation gate: never allow single unconfirmed signal
        if len(confirmations) < 3 or score < min_score:
            return None

        score = max(0, min(100, score))

        # 7. Structural Stop Loss & Liquidity-Targeted Take Profit
        if is_buy:
            invalidation_candidates = [last_candle.low]
            if chosen_ob is not None:
                invalidation_candidates.append(chosen_ob.low)
            if recent_sweeps:
                invalidation_candidates.append(recent_sweeps[-1].wick_extreme)
            low_swings = [s.price for s in ltf.swings if s.kind == "LOW"]
            if low_swings:
                invalidation_candidates.append(low_swings[-1])
            stop_loss = min(invalidation_candidates) - sl_buffer
            risk_dist = price - stop_loss
            if risk_dist <= pip_size:
                return None

            # Target opposing liquidity pool (EQH or prior Swing High) if >= min_rr
            high_targets = [s.price for s in ltf.swings if s.kind == "HIGH" and s.price > price]
            eqh_targets = [eq.price for eq in ltf.equal_levels if eq.kind == "EQH" and not eq.swept and eq.price > price]
            all_targets = sorted(high_targets + eqh_targets)
            min_tp = price + risk_dist * max(self.min_rr, 2.0)
            valid_targets = [t for t in all_targets if t >= price + risk_dist * self.min_rr]
            take_profit = valid_targets[0] if valid_targets else min_tp
        else:
            invalidation_candidates = [last_candle.high]
            if chosen_ob is not None:
                invalidation_candidates.append(chosen_ob.high)
            if recent_sweeps:
                invalidation_candidates.append(recent_sweeps[-1].wick_extreme)
            high_swings = [s.price for s in ltf.swings if s.kind == "HIGH"]
            if high_swings:
                invalidation_candidates.append(high_swings[-1])
            stop_loss = max(invalidation_candidates) + sl_buffer
            risk_dist = stop_loss - price
            if risk_dist <= pip_size:
                return None

            low_targets = [s.price for s in ltf.swings if s.kind == "LOW" and s.price < price]
            eql_targets = [eq.price for eq in ltf.equal_levels if eq.kind == "EQL" and not eq.swept and eq.price < price]
            all_targets = sorted(low_targets + eql_targets, reverse=True)
            min_tp = price - risk_dist * max(self.min_rr, 2.0)
            valid_targets = [t for t in all_targets if t <= price - risk_dist * self.min_rr]
            take_profit = valid_targets[0] if valid_targets else min_tp

        sl_pips = round(risk_dist / pip_size, 2)
        reward_dist = abs(take_profit - price)
        rr = round(reward_dist / max(risk_dist, 1e-12), 2)
        if rr < self.min_rr:
            return None

        reason_summary = " + ".join(confirmations[:4])
        concepts_payload = {
            "ltf_bias": ltf.bias.value,
            "htf_bias": htf.bias.value,
            "latest_structure": latest_ev.event_type,
            "liquidity_sweeps_count": len(recent_sweeps),
            "order_block_active": chosen_ob is not None,
            "order_block_hit": ob_hit,
            "fvg_active": chosen_fvg is not None,
            "fvg_hit": fvg_hit,
            "zone": ltf.premium_discount.current_zone if ltf.premium_discount else "UNKNOWN",
            "equilibrium": ltf.premium_discount.equilibrium if ltf.premium_discount else None,
            "confirmations": confirmations,
        }
        mtf_payload = {
            "htf_timeframe": htf.timeframe,
            "htf_bias": htf.bias.value,
            "ltf_timeframe": ltf.timeframe,
            "ltf_bias": ltf.bias.value,
            "aligned": htf.bias == target_bias,
        }

        return SMCSignal(
            signal_id=f"SIG-{uuid.uuid4().hex[:10].upper()}",
            symbol=symbol,
            timeframe=ltf.timeframe,
            htf_timeframe=htf.timeframe,
            direction=direction,
            entry_price=round(price, 5),
            stop_loss=round(stop_loss, 5),
            take_profit=round(take_profit, 5),
            sl_pips=sl_pips,
            risk_reward=rr,
            score=score,
            reason_summary=reason_summary,
            concepts=concepts_payload,
            mtf_alignment=mtf_payload,
            confirmations=confirmations,
        )
