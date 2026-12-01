"""
Core deterministic Smart Money Concepts detectors.
Strictly excludes RSI, MACD, moving averages, or any traditional indicator.
"""

from __future__ import annotations

from smc_engine.models import (
    Candle,
    FairValueGap,
    LiquidityLevel,
    LiquiditySweep,
    OrderBlock,
    PremiumDiscountZone,
    StructureEvent,
    SwingPoint,
    TrendBias,
)


def compute_median_candle_range(candles: list[Candle], lookback: int = 20) -> float:
    sample = candles[-lookback:] if len(candles) >= lookback else candles
    if not sample:
        return 0.0
    ranges = sorted(c.total_range for c in sample)
    return ranges[len(ranges) // 2]


def detect_swing_points(candles: list[Candle], left: int = 2, right: int = 2) -> list[SwingPoint]:
    """Identify structural Swing Highs and Swing Lows using pure price fractals."""
    swings: list[SwingPoint] = []
    if len(candles) < left + right + 1:
        return swings

    for i in range(left, len(candles) - right):
        window = candles[i - left : i + right + 1]
        center = candles[i]
        is_high = all(center.high >= c.high for j, c in enumerate(window) if j != left) and any(
            center.high > c.high for j, c in enumerate(window) if j != left
        )
        is_low = all(center.low <= c.low for j, c in enumerate(window) if j != left) and any(
            center.low < c.low for j, c in enumerate(window) if j != left
        )
        if is_high:
            swings.append(
                SwingPoint(index=i, timestamp=center.timestamp, price=center.high, kind="HIGH")
            )
        if is_low:
            swings.append(
                SwingPoint(index=i, timestamp=center.timestamp, price=center.low, kind="LOW")
            )
    swings.sort(key=lambda s: s.index)
    return swings


def detect_market_structure(
    candles: list[Candle], swings: list[SwingPoint]
) -> tuple[TrendBias, list[StructureEvent]]:
    """
    Detect BOS (Break of Structure) and CHoCH (Change of Character) using candle body closes
    beyond confirmed swing highs and swing lows.
    """
    events: list[StructureEvent] = []
    swing_highs = [s for s in swings if s.kind == "HIGH"]
    swing_lows = [s for s in swings if s.kind == "LOW"]

    if not swing_highs or not swing_lows:
        return TrendBias.RANGING, events

    bias = TrendBias.RANGING
    # Seed initial bias from first two swing highs/lows if available
    if len(swing_highs) >= 2 and len(swing_lows) >= 2:
        if swing_highs[1].price > swing_highs[0].price and swing_lows[1].price > swing_lows[0].price:
            bias = TrendBias.BULLISH
        elif swing_highs[1].price < swing_highs[0].price and swing_lows[1].price < swing_lows[0].price:
            bias = TrendBias.BEARISH

    broken_high_indices: set[int] = set()
    broken_low_indices: set[int] = set()

    for i, candle in enumerate(candles):
        prior_highs = [s for s in swing_highs if s.index < i and s.index not in broken_high_indices]
        prior_lows = [s for s in swing_lows if s.index < i and s.index not in broken_low_indices]

        if prior_highs:
            target_high = prior_highs[-1]
            if candle.close > target_high.price:
                broken_high_indices.add(target_high.index)
                event_type = "CHOCH" if bias == TrendBias.BEARISH else "BOS"
                events.append(
                    StructureEvent(
                        event_type=event_type,
                        direction="BULLISH",
                        index=i,
                        timestamp=candle.timestamp,
                        broken_level=target_high.price,
                        close_price=candle.close,
                        swing_index=target_high.index,
                    )
                )
                bias = TrendBias.BULLISH

        if prior_lows:
            target_low = prior_lows[-1]
            if candle.close < target_low.price:
                broken_low_indices.add(target_low.index)
                event_type = "CHOCH" if bias == TrendBias.BULLISH else "BOS"
                events.append(
                    StructureEvent(
                        event_type=event_type,
                        direction="BEARISH",
                        index=i,
                        timestamp=candle.timestamp,
                        broken_level=target_low.price,
                        close_price=candle.close,
                        swing_index=target_low.index,
                    )
                )
                bias = TrendBias.BEARISH

    return bias, events


def detect_equal_highs_lows(
    candles: list[Candle], swings: list[SwingPoint], tolerance: float
) -> list[LiquidityLevel]:
    """Detect Equal Highs (EQH) and Equal Lows (EQL) liquidity pools."""
    levels: list[LiquidityLevel] = []
    if tolerance <= 0:
        return levels

    for kind, label in (("HIGH", "EQH"), ("LOW", "EQL")):
        pts = [s for s in swings if s.kind == kind]
        used: set[int] = set()
        for idx_a, a in enumerate(pts):
            if a.index in used:
                continue
            cluster = [a]
            for b in pts[idx_a + 1 :]:
                if b.index in used:
                    continue
                if abs(b.price - a.price) <= tolerance:
                    cluster.append(b)
            if len(cluster) >= 2:
                for p in cluster:
                    used.add(p.index)
                avg_price = sum(p.price for p in cluster) / len(cluster)
                last_idx = max(p.index for p in cluster)
                swept = any(
                    (c.high > avg_price if label == "EQH" else c.low < avg_price)
                    for c in candles[last_idx + 1 :]
                )
                levels.append(
                    LiquidityLevel(
                        kind=label,
                        price=avg_price,
                        indices=tuple(p.index for p in cluster),
                        timestamps=tuple(p.timestamp for p in cluster),
                        swept=swept,
                    )
                )
    return levels


def detect_liquidity_sweeps(
    candles: list[Candle],
    swings: list[SwingPoint],
    equal_levels: list[LiquidityLevel],
) -> list[LiquiditySweep]:
    """
    Detect stop-hunt / liquidity sweeps: price wicks beyond a swing/equal level
    and closes back inside (rejection wick without body close break).
    """
    sweeps: list[LiquiditySweep] = []
    seen: set[tuple[int, str]] = set()

    # Check swing highs & swing lows
    for s in swings:
        for i in range(s.index + 1, len(candles)):
            c = candles[i]
            if s.kind == "HIGH":
                if c.high > s.price and c.close < s.price:
                    key = (i, "BUY_SIDE_SWEEP")
                    if key not in seen:
                        seen.add(key)
                        sweeps.append(
                            LiquiditySweep(
                                direction="BUY_SIDE_SWEEP",
                                index=i,
                                timestamp=c.timestamp,
                                swept_level=s.price,
                                wick_extreme=c.high,
                                close_price=c.close,
                                source_kind="SWING_HIGH",
                            )
                        )
                    break
                if c.close > s.price:
                    # Broken with body (BOS/CHoCH), no longer a pure unswept level
                    break
            else:
                if c.low < s.price and c.close > s.price:
                    key = (i, "SELL_SIDE_SWEEP")
                    if key not in seen:
                        seen.add(key)
                        sweeps.append(
                            LiquiditySweep(
                                direction="SELL_SIDE_SWEEP",
                                index=i,
                                timestamp=c.timestamp,
                                swept_level=s.price,
                                wick_extreme=c.low,
                                close_price=c.close,
                                source_kind="SWING_LOW",
                            )
                        )
                    break
                if c.close < s.price:
                    break

    # Also tag sweeps of EQH / EQL pools
    for eq in equal_levels:
        start_i = max(eq.indices) + 1
        for i in range(start_i, len(candles)):
            c = candles[i]
            if eq.kind == "EQH" and c.high > eq.price and c.close < eq.price:
                sweeps.append(
                    LiquiditySweep(
                        direction="BUY_SIDE_SWEEP",
                        index=i,
                        timestamp=c.timestamp,
                        swept_level=eq.price,
                        wick_extreme=c.high,
                        close_price=c.close,
                        source_kind="EQH",
                    )
                )
                break
            if eq.kind == "EQL" and c.low < eq.price and c.close > eq.price:
                sweeps.append(
                    LiquiditySweep(
                        direction="SELL_SIDE_SWEEP",
                        index=i,
                        timestamp=c.timestamp,
                        swept_level=eq.price,
                        wick_extreme=c.low,
                        close_price=c.close,
                        source_kind="EQL",
                    )
                )
                break

    sweeps.sort(key=lambda sw: sw.index)
    return sweeps


def detect_fair_value_gaps(candles: list[Candle], min_gap_size: float = 0.0) -> list[FairValueGap]:
    """Detect 3-candle Fair Value Gaps (Imbalances) and track mitigation."""
    fvgs: list[FairValueGap] = []
    if len(candles) < 3:
        return fvgs

    for i in range(1, len(candles) - 1):
        c0 = candles[i - 1]
        c1 = candles[i]
        c2 = candles[i + 1]

        # Bullish FVG: candle[i+1].low > candle[i-1].high
        if c2.low > c0.high and (c2.low - c0.high) >= min_gap_size:
            top = c2.low
            bottom = c0.high
            gap = top - bottom
            mitigated = False
            max_fill = 0.0
            for f in candles[i + 2 :]:
                if f.low <= bottom:
                    mitigated = True
                    max_fill = 1.0
                    break
                if f.low < top:
                    fill = (top - f.low) / max(gap, 1e-12)
                    max_fill = max(max_fill, min(fill, 1.0))
            fvgs.append(
                FairValueGap(
                    direction="BULLISH",
                    index=i,
                    timestamp=c1.timestamp,
                    top=top,
                    bottom=bottom,
                    mitigated=mitigated,
                    fill_ratio=round(max_fill, 3),
                )
            )

        # Bearish FVG: candle[i+1].high < candle[i-1].low
        if c2.high < c0.low and (c0.low - c2.high) >= min_gap_size:
            top = c0.low
            bottom = c2.high
            gap = top - bottom
            mitigated = False
            max_fill = 0.0
            for f in candles[i + 2 :]:
                if f.high >= top:
                    mitigated = True
                    max_fill = 1.0
                    break
                if f.high > bottom:
                    fill = (f.high - bottom) / max(gap, 1e-12)
                    max_fill = max(max_fill, min(fill, 1.0))
            fvgs.append(
                FairValueGap(
                    direction="BEARISH",
                    index=i,
                    timestamp=c1.timestamp,
                    top=top,
                    bottom=bottom,
                    mitigated=mitigated,
                    fill_ratio=round(max_fill, 3),
                )
            )

    return fvgs


def detect_order_blocks(
    candles: list[Candle],
    structure_events: list[StructureEvent],
    lookback_candles: int = 10,
) -> list[OrderBlock]:
    """
    Detect institutional Order Blocks:
    - Bullish OB: Last opposing (bearish) candle prior to a bullish BOS/CHoCH impulse.
    - Bearish OB: Last opposing (bullish) candle prior to a bearish BOS/CHoCH impulse.
    """
    obs: list[OrderBlock] = []
    seen_indices: set[tuple[int, str]] = set()

    for ev in structure_events:
        start_search = max(0, ev.index - lookback_candles)
        ob_idx: int | None = None
        if ev.direction == "BULLISH":
            for j in range(ev.index - 1, start_search - 1, -1):
                if candles[j].is_bearish:
                    ob_idx = j
                    break
            if ob_idx is None and ev.index > 0:
                ob_idx = ev.index - 1
            if ob_idx is not None and (ob_idx, "BULLISH") not in seen_indices:
                seen_indices.add((ob_idx, "BULLISH"))
                c = candles[ob_idx]
                mitigated = any(
                    f.close < c.low for f in candles[ev.index + 1 :]
                )
                obs.append(
                    OrderBlock(
                        direction="BULLISH",
                        index=ob_idx,
                        timestamp=c.timestamp,
                        high=c.high,
                        low=c.low,
                        body_high=max(c.open, c.close),
                        body_low=min(c.open, c.close),
                        caused_event=ev.event_type,
                        mitigated=mitigated,
                    )
                )
        else:
            for j in range(ev.index - 1, start_search - 1, -1):
                if candles[j].is_bullish:
                    ob_idx = j
                    break
            if ob_idx is None and ev.index > 0:
                ob_idx = ev.index - 1
            if ob_idx is not None and (ob_idx, "BEARISH") not in seen_indices:
                seen_indices.add((ob_idx, "BEARISH"))
                c = candles[ob_idx]
                mitigated = any(
                    f.close > c.high for f in candles[ev.index + 1 :]
                )
                obs.append(
                    OrderBlock(
                        direction="BEARISH",
                        index=ob_idx,
                        timestamp=c.timestamp,
                        high=c.high,
                        low=c.low,
                        body_high=max(c.open, c.close),
                        body_low=min(c.open, c.close),
                        caused_event=ev.event_type,
                        mitigated=mitigated,
                    )
                )

    return obs


def calculate_premium_discount(
    candles: list[Candle], swings: list[SwingPoint]
) -> PremiumDiscountZone | None:
    """Compute dealing range Premium, Discount, Equilibrium (50%), and OTE levels."""
    if not candles or not swings:
        return None

    highs = [s for s in swings if s.kind == "HIGH"]
    lows = [s for s in swings if s.kind == "LOW"]
    if not highs or not lows:
        range_high = max(c.high for c in candles[-30:])
        range_low = min(c.low for c in candles[-30:])
    else:
        range_high = highs[-1].price
        range_low = lows[-1].price
        if range_high <= range_low:
            range_high = max(h.price for h in highs[-3:])
            range_low = min(l.price for l in lows[-3:])
        if range_high <= range_low:
            return None

    span = range_high - range_low
    equilibrium = range_low + 0.5 * span
    current_price = candles[-1].close

    if abs(current_price - equilibrium) <= span * 0.03:
        zone = "EQUILIBRIUM"
    elif current_price < equilibrium:
        zone = "DISCOUNT"
    else:
        zone = "PREMIUM"

    return PremiumDiscountZone(
        range_high=round(range_high, 6),
        range_low=round(range_low, 6),
        equilibrium=round(equilibrium, 6),
        ote_bullish_top=round(range_low + 0.382 * span, 6),
        ote_bullish_bottom=round(range_low + 0.214 * span, 6),
        ote_bearish_bottom=round(range_low + 0.618 * span, 6),
        ote_bearish_top=round(range_low + 0.786 * span, 6),
        current_price=round(current_price, 6),
        current_zone=zone,
    )
