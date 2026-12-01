"""Strongly typed dataclasses for Smart Money Concepts analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Direction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class TrendBias(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    RANGING = "RANGING"


@dataclass(frozen=True)
class Candle:
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

    @property
    def is_bullish(self) -> bool:
        return self.close > self.open

    @property
    def is_bearish(self) -> bool:
        return self.close < self.open

    @property
    def body_size(self) -> float:
        return abs(self.close - self.open)

    @property
    def total_range(self) -> float:
        return max(self.high - self.low, 1e-12)


@dataclass(frozen=True)
class SwingPoint:
    index: int
    timestamp: str
    price: float
    kind: str  # "HIGH" | "LOW"


@dataclass(frozen=True)
class StructureEvent:
    event_type: str  # "BOS" | "CHOCH"
    direction: str  # "BULLISH" | "BEARISH"
    index: int
    timestamp: str
    broken_level: float
    close_price: float
    swing_index: int


@dataclass(frozen=True)
class LiquidityLevel:
    kind: str  # "EQH" | "EQL"
    price: float
    indices: tuple[int, ...]
    timestamps: tuple[str, ...]
    swept: bool = False


@dataclass(frozen=True)
class LiquiditySweep:
    direction: str  # "BUY_SIDE_SWEEP" (bearish reversal) | "SELL_SIDE_SWEEP" (bullish reversal)
    index: int
    timestamp: str
    swept_level: float
    wick_extreme: float
    close_price: float
    source_kind: str  # "SWING_HIGH" | "SWING_LOW" | "EQH" | "EQL"


@dataclass(frozen=True)
class OrderBlock:
    direction: str  # "BULLISH" | "BEARISH"
    index: int
    timestamp: str
    high: float
    low: float
    body_high: float
    body_low: float
    caused_event: str  # "BOS" | "CHOCH"
    mitigated: bool = False


@dataclass(frozen=True)
class FairValueGap:
    direction: str  # "BULLISH" | "BEARISH"
    index: int  # middle candle index
    timestamp: str
    top: float
    bottom: float
    mitigated: bool = False
    fill_ratio: float = 0.0


@dataclass(frozen=True)
class PremiumDiscountZone:
    range_high: float
    range_low: float
    equilibrium: float
    ote_bullish_top: float  # 0.382 from low (61.8% retracement from high)
    ote_bullish_bottom: float  # 0.214 from low (78.6% retracement from high)
    ote_bearish_bottom: float  # 0.618 from low
    ote_bearish_top: float  # 0.786 from low
    current_price: float
    current_zone: str  # "PREMIUM" | "DISCOUNT" | "EQUILIBRIUM"


@dataclass
class TimeframeAnalysis:
    symbol: str
    timeframe: str
    bias: TrendBias
    swings: list[SwingPoint]
    structure_events: list[StructureEvent]
    equal_levels: list[LiquidityLevel]
    sweeps: list[LiquiditySweep]
    order_blocks: list[OrderBlock]
    fvgs: list[FairValueGap]
    premium_discount: PremiumDiscountZone | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "bias": self.bias.value,
            "swings": [asdict(s) for s in self.swings[-12:]],
            "structure_events": [asdict(e) for e in self.structure_events[-10:]],
            "equal_levels": [asdict(l) for l in self.equal_levels[-8:]],
            "sweeps": [asdict(sw) for sw in self.sweeps[-8:]],
            "order_blocks": [asdict(ob) for ob in self.order_blocks[-8:]],
            "fvgs": [asdict(f) for f in self.fvgs[-8:]],
            "premium_discount": asdict(self.premium_discount) if self.premium_discount else None,
        }


@dataclass
class SMCSignal:
    signal_id: str
    symbol: str
    timeframe: str
    htf_timeframe: str
    direction: Direction
    entry_price: float
    stop_loss: float
    take_profit: float
    sl_pips: float
    risk_reward: float
    score: int
    reason_summary: str
    concepts: dict[str, Any]
    mtf_alignment: dict[str, Any]
    confirmations: list[str] = field(default_factory=list)
    disclaimer: str = "تحليل احتمالي مبني على قواعد SMC فقط؛ لا توجد أي ضمانات للربح."

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["direction"] = self.direction.value
        return data
