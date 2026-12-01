"""
Structured Learning & Performance Reporting Engine.
Records and analyzes signals, orders, trades, SMC patterns, win/loss reasons,
symbol performance, and timeframe performance.
Strictly advisory: NEVER alters risk, multipliers, or daily loss limits automatically,
and explicitly flags insufficient sample size (< 30 closed trades).
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from database.db import DatabaseManager, utc_now_iso

MIN_TRADES_FOR_SIGNIFICANCE = 30


class LearningEngine:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def generate_report(self, include_test_mode: bool = True) -> dict[str, Any]:
        filter_clause = "" if include_test_mode else "AND is_test_mode = 0"
        closed = self.db.query_all(
            f"""
            SELECT * FROM trades
            WHERE status = 'CLOSED' AND is_system_trade = 1 {filter_clause}
            ORDER BY closed_at ASC
            """
        )

        total = len(closed)
        wins = [t for t in closed if (float(t["profit_usd"]) + float(t["commission"]) + float(t["swap"])) > 0]
        losses = [t for t in closed if (float(t["profit_usd"]) + float(t["commission"]) + float(t["swap"])) <= 0]

        gross_profit = sum(
            float(t["profit_usd"]) + float(t["commission"]) + float(t["swap"]) for t in wins
        )
        gross_loss = abs(
            sum(float(t["profit_usd"]) + float(t["commission"]) + float(t["swap"]) for t in losses)
        )
        net_profit = round(gross_profit - gross_loss, 2)
        win_rate = round((len(wins) / total) * 100.0, 2) if total > 0 else 0.0
        profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (round(gross_profit, 2) if gross_profit > 0 else 0.0)

        # Pair performance
        by_symbol: dict[str, dict[str, Any]] = defaultdict(lambda: {"trades": 0, "wins": 0, "net_pnl": 0.0})
        by_timeframe: dict[str, dict[str, Any]] = defaultdict(lambda: {"trades": 0, "wins": 0, "net_pnl": 0.0})
        by_pattern: dict[str, dict[str, Any]] = defaultdict(lambda: {"trades": 0, "wins": 0, "net_pnl": 0.0})

        for t in closed:
            net = float(t["profit_usd"]) + float(t["commission"]) + float(t["swap"])
            won = net > 0
            sym = t["symbol"]
            tf = t["timeframe"] or "M15"
            pat = t["smc_pattern"] or "غير مصنف"

            for bucket in (by_symbol[sym], by_timeframe[tf], by_pattern[pat]):
                bucket["trades"] += 1
                if won:
                    bucket["wins"] += 1
                bucket["net_pnl"] = round(bucket["net_pnl"] + net, 2)

        def finalize_breakdown(raw: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
            out = []
            for key, stats in raw.items():
                wr = round((stats["wins"] / stats["trades"]) * 100.0, 1) if stats["trades"] else 0.0
                out.append({"key": key, "win_rate": wr, **stats})
            out.sort(key=lambda x: x["net_pnl"], reverse=True)
            return out

        data_sufficient = total >= MIN_TRADES_FOR_SIGNIFICANCE
        recommendations: list[str] = []
        if not data_sufficient:
            recommendations.append(
                f"عدد الصفقات المغلقة ({total}) غير كافٍ إحصائياً للاستنتاج (الحد الأدنى {MIN_TRADES_FOR_SIGNIFICANCE} صفقة). لا توجد توصيات تلقائية مؤكدة بعد."
            )
        else:
            sym_stats = finalize_breakdown(by_symbol)
            for s in sym_stats:
                if s["trades"] >= 10 and s["win_rate"] < 40.0:
                    recommendations.append(
                        f"تنبيه استشاري: أداء {s['key']} منخفض ({s['win_rate']}% عبر {s['trades']} صفقة). يُنصح بمراجعة شروط التصفية يدوياً."
                    )
            if not recommendations:
                recommendations.append("الأداء العام مستقر ضمن المعايير الإحصائية؛ لم تُرصد انحرافات تستدعي تعديل القواعد.")

        report = {
            "total_closed_trades": total,
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": win_rate,
            "profit_factor": profit_factor,
            "net_profit_usd": net_profit,
            "data_sufficient": data_sufficient,
            "min_required_trades": MIN_TRADES_FOR_SIGNIFICANCE,
            "auto_risk_modification_allowed": False,
            "by_symbol": finalize_breakdown(by_symbol),
            "by_timeframe": finalize_breakdown(by_timeframe),
            "by_pattern": finalize_breakdown(by_pattern),
            "recommendations": recommendations,
            "generated_at": utc_now_iso(),
        }

        self.db.execute(
            """
            INSERT INTO learning_snapshots (
                total_closed_trades, win_rate, profit_factor, summary_json,
                recommendations_json, data_sufficient, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                total,
                win_rate,
                profit_factor,
                json.dumps(
                    {
                        "by_symbol": report["by_symbol"],
                        "by_timeframe": report["by_timeframe"],
                    },
                    ensure_ascii=False,
                ),
                json.dumps(recommendations, ensure_ascii=False),
                1 if data_sufficient else 0,
                report["generated_at"],
            ),
        )
        return report
