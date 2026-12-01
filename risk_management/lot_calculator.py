"""
Broker-accurate lot size calculator.
Never equates USD risk to lot size; computes volume strictly from entry, SL,
tick size, tick value, contract size, account currency, and broker volume constraints.
Rejects execution if broker minimum/step constraints cannot be satisfied without raising risk.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class BrokerSymbolSpec:
    symbol: str
    digits: int
    point: float
    tick_size: float
    tick_value: float  # Monetary value in account currency per 1.0 lot per 1 tick_size move
    contract_size: float
    volume_min: float
    volume_max: float
    volume_step: float
    spread_points: int = 0
    stops_level: int = 0
    account_currency: str = "USD"
    currency_to_usd_rate: float = 1.0  # Converts account currency to USD (1.0 when USD)


@dataclass(frozen=True)
class LotCalculationResult:
    approved: bool
    lot_size: float
    raw_lot: float
    estimated_risk_usd: float
    sl_distance_price: float
    sl_ticks: float
    loss_per_lot_usd: float
    reason: str


def _decimals_for_step(step: float) -> int:
    text = f"{step:.8f}".rstrip("0")
    if "." not in text:
        return 0
    return len(text.split(".")[1])


def calculate_lot_size(
    risk_usd: float,
    entry_price: float,
    stop_loss: float,
    spec: BrokerSymbolSpec,
) -> LotCalculationResult:
    if risk_usd <= 0:
        return LotCalculationResult(
            approved=False,
            lot_size=0.0,
            raw_lot=0.0,
            estimated_risk_usd=0.0,
            sl_distance_price=0.0,
            sl_ticks=0.0,
            loss_per_lot_usd=0.0,
            reason="مبلغ المخاطرة يجب أن يكون أكبر من صفر.",
        )

    if spec.tick_size <= 0 or spec.tick_value <= 0 or spec.volume_step <= 0:
        return LotCalculationResult(
            approved=False,
            lot_size=0.0,
            raw_lot=0.0,
            estimated_risk_usd=0.0,
            sl_distance_price=0.0,
            sl_ticks=0.0,
            loss_per_lot_usd=0.0,
            reason="بيانات العقد أو قيمة النقطة من الوسيط غير صالحة.",
        )

    sl_distance = abs(entry_price - stop_loss)
    if sl_distance <= spec.point:
        return LotCalculationResult(
            approved=False,
            lot_size=0.0,
            raw_lot=0.0,
            estimated_risk_usd=0.0,
            sl_distance_price=sl_distance,
            sl_ticks=0.0,
            loss_per_lot_usd=0.0,
            reason="مسافة وقف الخسارة قريبة جداً أو تساوي صفراً.",
        )

    # Check broker minimum stop distance if specified
    if spec.stops_level > 0 and sl_distance < spec.stops_level * spec.point:
        return LotCalculationResult(
            approved=False,
            lot_size=0.0,
            raw_lot=0.0,
            estimated_risk_usd=0.0,
            sl_distance_price=sl_distance,
            sl_ticks=0.0,
            loss_per_lot_usd=0.0,
            reason="مسافة وقف الخسارة أقل من الحد الأدنى المسموح به لدى الوسيط (Stops Level).",
        )

    sl_ticks = sl_distance / spec.tick_size
    tick_value_usd = spec.tick_value * max(spec.currency_to_usd_rate, 1e-9)
    loss_per_lot_usd = sl_ticks * tick_value_usd

    if loss_per_lot_usd <= 0:
        return LotCalculationResult(
            approved=False,
            lot_size=0.0,
            raw_lot=0.0,
            estimated_risk_usd=0.0,
            sl_distance_price=sl_distance,
            sl_ticks=sl_ticks,
            loss_per_lot_usd=0.0,
            reason="تعذر حساب الخسارة للوت الواحد.",
        )

    raw_lot = risk_usd / loss_per_lot_usd

    # Floor down to broker volume_step so we NEVER raise risk above user budget
    steps = math.floor((raw_lot + 1e-12) / spec.volume_step)
    decimals = _decimals_for_step(spec.volume_step)
    quantized_lot = round(steps * spec.volume_step, decimals)

    if quantized_lot < spec.volume_min:
        min_lot_risk = round(spec.volume_min * loss_per_lot_usd, 2)
        return LotCalculationResult(
            approved=False,
            lot_size=0.0,
            raw_lot=round(raw_lot, 6),
            estimated_risk_usd=min_lot_risk,
            sl_distance_price=round(sl_distance, spec.digits),
            sl_ticks=round(sl_ticks, 2),
            loss_per_lot_usd=round(loss_per_lot_usd, 4),
            reason=(
                f"رفض التنفيذ: اللوت المحسوب ({raw_lot:.4f}) أقل من الحد الأدنى للوسيط "
                f"({spec.volume_min}) الذي يتطلب مخاطرة ${min_lot_risk:.2f} تتجاوز المسموح (${risk_usd:.2f})."
            ),
        )

    if quantized_lot > spec.volume_max:
        return LotCalculationResult(
            approved=False,
            lot_size=0.0,
            raw_lot=round(raw_lot, 6),
            estimated_risk_usd=round(risk_usd, 2),
            sl_distance_price=round(sl_distance, spec.digits),
            sl_ticks=round(sl_ticks, 2),
            loss_per_lot_usd=round(loss_per_lot_usd, 4),
            reason=f"رفض التنفيذ: حجم اللوت المطلوب ({quantized_lot}) يتجاوز الحد الأقصى للوسيط ({spec.volume_max}).",
        )

    actual_risk_usd = round(quantized_lot * loss_per_lot_usd, 2)
    return LotCalculationResult(
        approved=True,
        lot_size=quantized_lot,
        raw_lot=round(raw_lot, 6),
        estimated_risk_usd=actual_risk_usd,
        sl_distance_price=round(sl_distance, spec.digits),
        sl_ticks=round(sl_ticks, 2),
        loss_per_lot_usd=round(loss_per_lot_usd, 4),
        reason="تم حساب حجم اللوت بنجاح ضمن حدود المخاطرة وشروط الوسيط.",
    )
