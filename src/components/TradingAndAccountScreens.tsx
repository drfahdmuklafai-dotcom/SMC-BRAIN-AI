import React, { useEffect, useState } from 'react';
import type { DashboardPayload, SignalRecord, TradeRecord } from '../types';

interface Props {
  screen:
    | 'open_positions'
    | 'trade_history'
    | 'money_management'
    | 'risk_management'
    | 'trading_settings';
  dashboard: DashboardPayload;
  signals: SignalRecord[];
  openTrades: TradeRecord[];
  closedTrades: TradeRecord[];
  apiCall: <T = unknown>(method: string, path: string, body?: unknown) => Promise<T>;
  onRefresh: () => Promise<void>;
  notify: (msg: string, isError?: boolean) => void;
}

export const TradingAndAccountScreens: React.FC<Props> = ({
  screen,
  dashboard,
  signals,
  openTrades,
  closedTrades,
  apiCall,
  onRefresh,
  notify,
}) => {
  const { config, daily_protection: prot } = dashboard;

  // Open positions close state
  const [closeInputs, setCloseInputs] = useState<Record<string, { price: string; profit: string }>>({});

  // History filter
  const [historyFilter, setHistoryFilter] = useState('');

  // Money management & multipliers state
  const [customRisk, setCustomRisk] = useState(String(config.risk_amount_usd));
  const [maxSteps, setMaxSteps] = useState(String(config.max_multiplier_steps));
  const [maxTradeUsd, setMaxTradeUsd] = useState(String(config.max_trade_amount_usd));

  // Risk management state
  const [customDailyLoss, setCustomDailyLoss] = useState(String(config.daily_loss_limit_usd));
  const [maxConsec, setMaxConsec] = useState(String(config.max_consecutive_losses));
  const [maxExposure, setMaxExposure] = useState(String(config.max_total_exposure_usd));

  // Trading settings state
  const [tradingTab, setTradingTab] = useState<'all' | 'manual' | 'auto' | 'paper' | 'lot' | 'sltp'>('all');
  const [manSymbol, setManSymbol] = useState(config.monitored_pairs[0] || 'EURUSD');
  const [manEntry, setManEntry] = useState('1.08500');
  const [manSl, setManSl] = useState('1.08250');
  const [manTp, setManTp] = useState('1.09000');
  const [maxSpreadInput, setMaxSpreadInput] = useState(String(config.max_spread_points));

  useEffect(() => {
    setCustomRisk(String(config.risk_amount_usd));
    setMaxSteps(String(config.max_multiplier_steps));
    setMaxTradeUsd(String(config.max_trade_amount_usd));
    setCustomDailyLoss(String(config.daily_loss_limit_usd));
    setMaxConsec(String(config.max_consecutive_losses));
    setMaxExposure(String(config.max_total_exposure_usd));
    setMaxSpreadInput(String(config.max_spread_points));
  }, [config]);

  const updateConfig = async (patch: Record<string, unknown>, msg: string) => {
    try {
      await apiCall('PUT', '/api/config', patch);
      await onRefresh();
      notify(msg);
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  if (screen === 'open_positions') {
    return (
      <div className="space-y-6">
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">
              الصفقات المفتوحة (<span className="font-mono-tabular">{openTrades.length}</span>)
            </h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              تتم حماية الصفقات اليدوية المفتوحة خارج النظام ولا يمسها الإغلاق الآلي أو حد الخسارة اليومية.
            </p>
          </div>

          {openTrades.length === 0 ? (
            <p className="text-xs text-slate-400 py-4">لا توجد صفقات مفتوحة حالياً.</p>
          ) : (
            <>
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-xs text-right">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="p-3">المعرف</th>
                      <th className="p-3">الزوج</th>
                      <th className="p-3">الاتجاه</th>
                      <th className="p-3">اللوت</th>
                      <th className="p-3">الفتح</th>
                      <th className="p-3">SL / TP</th>
                      <th className="p-3">الربح العائم</th>
                      <th className="p-3">الملكية</th>
                      <th className="p-3">إجراء</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {openTrades.map((t) => {
                      const inp = closeInputs[t.trade_id] || { price: String(t.open_price), profit: '5.0' };
                      return (
                        <tr key={t.trade_id} className="hover:bg-slate-800/40">
                          <td className="p-3 font-mono-tabular">{t.trade_id}</td>
                          <td className="p-3 font-semibold text-slate-100 font-mono-tabular">{t.symbol}</td>
                          <td className="p-3 font-mono-tabular">{t.direction}</td>
                          <td className="p-3 font-mono-tabular">{t.lot_size}</td>
                          <td className="p-3 font-mono-tabular">{t.open_price}</td>
                          <td className="p-3 font-mono-tabular">
                            {t.sl} / {t.tp}
                          </td>
                          <td
                            className={`p-3 font-semibold font-mono-tabular ${
                              t.profit_usd >= 0 ? 'text-emerald-400' : 'text-red-400'
                            }`}
                          >
                            ${t.profit_usd.toFixed(2)}
                          </td>
                          <td className="p-3">{t.is_system_trade ? 'صفقة نظام' : 'يدوية محمية'}</td>
                          <td className="p-3">
                            {t.is_system_trade && t.is_test_mode ? (
                              <div className="flex items-center gap-2">
                                <input
                                  value={inp.profit}
                                  onChange={(e) =>
                                    setCloseInputs({ ...closeInputs, [t.trade_id]: { ...inp, profit: e.target.value } })
                                  }
                                  dir="ltr"
                                  className="w-20 px-2 py-1.5 bg-slate-950 border border-slate-800 rounded text-xs font-mono-tabular text-slate-100"
                                  title="الربح أو الخسارة بالدولار"
                                />
                                <button
                                  type="button"
                                  onClick={async () => {
                                    try {
                                      await apiCall('POST', `/api/trades/${t.trade_id}/close`, {
                                        close_price: Number(inp.price),
                                        profit_usd: Number(inp.profit),
                                        reason: 'إغلاق من لوحة التحكم',
                                      });
                                      await onRefresh();
                                      notify(`تم إغلاق ${t.trade_id}`);
                                    } catch (e: any) {
                                      notify(e.message, true);
                                    }
                                  }}
                                  className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-100 rounded cursor-pointer whitespace-nowrap"
                                >
                                  إغلاق
                                </button>
                              </div>
                            ) : (
                              <span className="text-slate-400">محمية / MT5</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="md:hidden space-y-3">
                {openTrades.map((t) => {
                  const inp = closeInputs[t.trade_id] || { price: String(t.open_price), profit: '5.0' };
                  return (
                    <div key={t.trade_id} className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-2 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2 font-bold text-slate-100">
                        <span className="font-mono-tabular">
                          {t.symbol} · {t.direction}
                        </span>
                        <span className={`font-mono-tabular ${t.profit_usd >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                          ${t.profit_usd.toFixed(2)}
                        </span>
                      </div>
                      <div className="text-slate-400">
                        اللوت: <span className="font-mono-tabular">{t.lot_size}</span> · فتح:{' '}
                        <span className="font-mono-tabular">{t.open_price}</span>
                      </div>
                      <div className="text-slate-400">
                        SL: <span className="font-mono-tabular">{t.sl}</span> · TP:{' '}
                        <span className="font-mono-tabular">{t.tp}</span>
                      </div>
                      {t.is_system_trade && t.is_test_mode && (
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <input
                            value={inp.profit}
                            onChange={(e) =>
                              setCloseInputs({ ...closeInputs, [t.trade_id]: { ...inp, profit: e.target.value } })
                            }
                            dir="ltr"
                            className="flex-1 min-w-[90px] px-2.5 py-2 bg-slate-900 border border-slate-800 rounded text-xs font-mono-tabular text-slate-100 min-h-[40px]"
                          />
                          <button
                            type="button"
                            onClick={async () => {
                              try {
                                await apiCall('POST', `/api/trades/${t.trade_id}/close`, {
                                  close_price: Number(inp.price),
                                  profit_usd: Number(inp.profit),
                                  reason: 'إغلاق من الهاتف',
                                });
                                await onRefresh();
                                notify(`تم إغلاق ${t.trade_id}`);
                              } catch (e: any) {
                                notify(e.message, true);
                              }
                            }}
                            className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-slate-100 rounded-md cursor-pointer shrink-0 min-h-[40px]"
                          >
                            إغلاق
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </section>
      </div>
    );
  }

  if (screen === 'trade_history') {
    const filtered = closedTrades.filter((t) => {
      if (!historyFilter.trim()) return true;
      const q = historyFilter.trim().toUpperCase();
      return t.symbol.toUpperCase().includes(q) || t.direction.toUpperCase().includes(q) || t.trade_id.toUpperCase().includes(q);
    });

    return (
      <div className="space-y-6">
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-800 pb-3">
            <div className="min-w-0 flex-1 space-y-0.5">
              <h2 className="text-base font-semibold text-slate-100 leading-snug">
                سجل الصفقات المغلقة (<span className="font-mono-tabular">{filtered.length}</span>)
              </h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                يشمل الربح والخسارة والعمولات والمبادلات والسبب الهيكلي لكل صفقة.
              </p>
            </div>
            <input
              type="search"
              value={historyFilter}
              onChange={(e) => setHistoryFilter(e.target.value)}
              placeholder="بحث بالزوج أو المعرف..."
              className="w-full sm:w-64 min-w-0 px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-xs text-slate-100 min-h-[40px]"
            />
          </div>

          {filtered.length === 0 ? (
            <p className="text-xs text-slate-400 py-4">لا توجد صفقات مغلقة مطابقة للبحث.</p>
          ) : (
            <>
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-xs text-right">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="p-3">المعرف</th>
                      <th className="p-3">الزوج</th>
                      <th className="p-3">الاتجاه</th>
                      <th className="p-3">اللوت</th>
                      <th className="p-3">الفتح → الإغلاق</th>
                      <th className="p-3">الصافي</th>
                      <th className="p-3">العمولة / المبادلة</th>
                      <th className="p-3">السبب</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {filtered.map((t) => (
                      <tr key={t.trade_id} className="hover:bg-slate-800/40">
                        <td className="p-3 font-mono-tabular">{t.trade_id}</td>
                        <td className="p-3 font-semibold text-slate-100 font-mono-tabular">{t.symbol}</td>
                        <td className="p-3 font-mono-tabular">{t.direction}</td>
                        <td className="p-3 font-mono-tabular">{t.lot_size}</td>
                        <td className="p-3 font-mono-tabular">
                          {t.open_price} → {t.close_price ?? '-'}
                        </td>
                        <td
                          className={`p-3 font-semibold font-mono-tabular ${
                            t.profit_usd >= 0 ? 'text-emerald-400' : 'text-red-400'
                          }`}
                        >
                          ${t.profit_usd.toFixed(2)}
                        </td>
                        <td className="p-3 font-mono-tabular">
                          ${t.commission.toFixed(2)} / ${t.swap.toFixed(2)}
                        </td>
                        <td className="p-3">{t.win_loss_reason || t.smc_pattern || '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="md:hidden space-y-3">
                {filtered.map((t) => (
                  <div key={t.trade_id} className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-bold text-slate-100">
                      <span className="font-mono-tabular">
                        {t.symbol} · {t.direction}
                      </span>
                      <span className={`font-mono-tabular ${t.profit_usd >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                        ${t.profit_usd.toFixed(2)}
                      </span>
                    </div>
                    <div className="text-slate-400">
                      اللوت: <span className="font-mono-tabular">{t.lot_size}</span> ·{' '}
                      <span className="font-mono-tabular">
                        {t.open_price} → {t.close_price ?? '-'}
                      </span>
                    </div>
                    <div className="text-slate-400 break-words">
                      عمولة: <span className="font-mono-tabular">${t.commission.toFixed(2)}</span> ·{' '}
                      {t.win_loss_reason || t.smc_pattern || '-'}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </section>
      </div>
    );
  }

  if (screen === 'money_management') {
    return (
      <div className="space-y-6">
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">مبلغ المخاطرة لكل صفقة (USD)</h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              لا يُعامل المبلغ الدولاري كحجم لوت؛ يحسب الخادم اللوت رياضياً وفق مسافة وقف الخسارة وقيمة النقطة وشروط الوسيط.
            </p>
          </div>

          <div className="text-sm font-semibold text-slate-100">
            المخاطرة النشطة: <span className="font-mono-tabular text-emerald-400">${config.risk_amount_usd.toFixed(2)}</span>
          </div>

          <div className="flex flex-wrap gap-2.5">
            {[1, 2, 5, 10].map((v) => (
              <button
                key={v}
                type="button"
                onClick={() => updateConfig({ risk_amount_usd: v, risk_preset: String(v) }, `تم تعيين المخاطرة إلى $${v}`)}
                className={`px-4 py-2 text-xs font-mono-tabular rounded-lg cursor-pointer min-h-[40px] ${
                  config.risk_amount_usd === v
                    ? 'bg-emerald-600 text-slate-950 font-bold'
                    : 'bg-slate-950 border border-slate-800 text-slate-200 hover:bg-slate-800'
                }`}
              >
                ${v} USD
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <input
              type="number"
              min="0.5"
              step="0.5"
              value={customRisk}
              onChange={(e) => setCustomRisk(e.target.value)}
              dir="ltr"
              className="w-40 min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-sm font-mono-tabular text-slate-100 min-h-[44px]"
            />
            <button
              type="button"
              onClick={() => updateConfig({ risk_amount_usd: Number(customRisk), risk_preset: 'CUSTOM' }, 'تم حفظ مبلغ المخاطرة المخصص.')}
              className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[44px]"
            >
              تطبيق مبلغ مخصص
            </button>
          </div>
        </section>

        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-5">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">نظام المضاعفات المقيد</h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              تخضع المضاعفات لحدود سقف صارمة لمنع تضاعف المخاطرة غير المنضبط ولا تتغير تلقائياً أبداً.
            </p>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs font-semibold text-slate-200">تفعيل المضاعفات المقيدة</span>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => updateConfig({ multipliers_enabled: true }, 'تم تشغيل نظام المضاعفات المقيد.')}
                className={`px-4 py-2 text-xs rounded-lg cursor-pointer min-h-[40px] ${
                  config.multipliers_enabled ? 'bg-emerald-600 text-slate-950 font-bold' : 'bg-slate-950 border border-slate-800 text-slate-300'
                }`}
              >
                مفعّل
              </button>
              <button
                type="button"
                onClick={() => updateConfig({ multipliers_enabled: false }, 'تم إيقاف نظام المضاعفات.')}
                className={`px-4 py-2 text-xs rounded-lg cursor-pointer min-h-[40px] ${
                  !config.multipliers_enabled ? 'bg-slate-700 text-white font-bold' : 'bg-slate-950 border border-slate-800 text-slate-300'
                }`}
              >
                معطّل
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <span className="text-xs text-slate-400">معامل المضاعفة:</span>
            {[1.5, 2, 3].map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => updateConfig({ multiplier_factor: f }, `تم اختيار معامل ${f}x`)}
                className={`px-3.5 py-2 text-xs font-mono-tabular rounded-lg cursor-pointer min-h-[40px] ${
                  config.multiplier_factor === f
                    ? 'bg-emerald-600 text-slate-950 font-bold'
                    : 'bg-slate-950 border border-slate-800 text-slate-200'
                }`}
              >
                {f}x
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5 min-w-0">
              <label className="block text-xs font-semibold text-slate-200">أقصى خطوات مضاعفة</label>
              <input
                type="number"
                value={maxSteps}
                onChange={(e) => setMaxSteps(e.target.value)}
                dir="ltr"
                className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
              />
            </div>
            <div className="space-y-1.5 min-w-0">
              <label className="block text-xs font-semibold text-slate-200">أقصى مخاطرة لصفقة واحدة ($)</label>
              <input
                type="number"
                value={maxTradeUsd}
                onChange={(e) => setMaxTradeUsd(e.target.value)}
                dir="ltr"
                className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
              />
            </div>
          </div>

          <button
            type="button"
            onClick={() =>
              updateConfig(
                {
                  max_multiplier_steps: Number(maxSteps),
                  max_trade_amount_usd: Number(maxTradeUsd),
                },
                'تم حفظ ضوابط المضاعفات.'
              )
            }
            className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[40px]"
          >
            حفظ إعدادات المضاعفات
          </button>
        </section>
      </div>
    );
  }

  if (screen === 'risk_management') {
    return (
      <div className="space-y-6">
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">التحكم في عدد الصفقات والتعرض الإجمالي</h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              خياران متبادلان بين الصفقة الواحدة والصفقات المتعددة مع حدود أمان للتعرض والخسائر المتتالية.
            </p>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => updateConfig({ trade_mode: 'SINGLE' }, 'تم تفعيل وضع الصفقة الواحدة.')}
              className={`px-4 py-2.5 text-xs rounded-lg cursor-pointer min-h-[40px] ${
                config.trade_mode === 'SINGLE'
                  ? 'bg-emerald-600 text-slate-950 font-bold'
                  : 'bg-slate-950 border border-slate-800 text-slate-200'
              }`}
            >
              صفقة واحدة (Single Trade)
            </button>
            <button
              type="button"
              onClick={() =>
                updateConfig(
                  { trade_mode: 'MULTIPLE', max_open_trades: config.max_open_trades >= 2 ? config.max_open_trades : 3 },
                  'تم تفعيل وضع الصفقات المتعددة.'
                )
              }
              className={`px-4 py-2.5 text-xs rounded-lg cursor-pointer min-h-[40px] ${
                config.trade_mode === 'MULTIPLE'
                  ? 'bg-emerald-600 text-slate-950 font-bold'
                  : 'bg-slate-950 border border-slate-800 text-slate-200'
              }`}
            >
              صفقات متعددة (Multiple Trades)
            </button>
          </div>

          {config.trade_mode === 'MULTIPLE' && (
            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <span className="text-xs text-slate-400">الحد الأقصى للصفقات المفتوحة:</span>
              {[2, 3, 5, 10].map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => updateConfig({ max_open_trades: c }, `تم تحديد الحد الأقصى بـ ${c} صفقات.`)}
                  className={`px-3.5 py-2 text-xs font-mono-tabular rounded-lg cursor-pointer min-h-[40px] ${
                    config.max_open_trades === c
                      ? 'bg-emerald-600 text-slate-950 font-bold'
                      : 'bg-slate-950 border border-slate-800 text-slate-200'
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
            <div className="space-y-1.5 min-w-0">
              <label className="block text-xs font-semibold text-slate-200">أقصى خسائر متتالية قبل التوقف</label>
              <input
                type="number"
                value={maxConsec}
                onChange={(e) => setMaxConsec(e.target.value)}
                dir="ltr"
                className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
              />
            </div>
            <div className="space-y-1.5 min-w-0">
              <label className="block text-xs font-semibold text-slate-200">أقصى تعرض إجمالي مفتوح ($)</label>
              <input
                type="number"
                value={maxExposure}
                onChange={(e) => setMaxExposure(e.target.value)}
                dir="ltr"
                className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
              />
            </div>
          </div>

          <button
            type="button"
            onClick={() =>
              updateConfig(
                {
                  max_consecutive_losses: Number(maxConsec),
                  max_total_exposure_usd: Number(maxExposure),
                },
                'تم حفظ حدود المخاطر.'
              )
            }
            className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[40px]"
          >
            حفظ حدود التعرض والخسائر
          </button>
        </section>

        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">الحماية اليومية من الخسارة (Daily Loss Limit)</h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              تجمع الخسارة المغلقة والعائمة والعمولات والمبادلات خلال يوم الوسيط، وعند بلوغ الحد يتوقف النظام نهائياً حتى إعادة الضبط اليدوية.
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5">
            {[10, 20, 50, 100].map((v) => (
              <button
                key={v}
                type="button"
                onClick={() => updateConfig({ daily_loss_limit_usd: v }, `تم ضبط حد الخسارة اليومية عند $${v}`)}
                className={`px-4 py-2 text-xs font-mono-tabular rounded-lg cursor-pointer min-h-[40px] ${
                  config.daily_loss_limit_usd === v
                    ? 'bg-emerald-600 text-slate-950 font-bold'
                    : 'bg-slate-950 border border-slate-800 text-slate-200'
                }`}
              >
                ${v} USD
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <input
              type="number"
              value={customDailyLoss}
              onChange={(e) => setCustomDailyLoss(e.target.value)}
              dir="ltr"
              className="w-40 min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-sm font-mono-tabular text-slate-100 min-h-[44px]"
            />
            <button
              type="button"
              onClick={() => updateConfig({ daily_loss_limit_usd: Number(customDailyLoss) }, 'تم حفظ الحد اليومي المخصص.')}
              className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs rounded-lg cursor-pointer min-h-[44px]"
            >
              تطبيق حد مخصص
            </button>
          </div>

          <div className="space-y-2">
            <div className="text-xs font-semibold text-slate-300">السلوك عند بلوغ الحد اليومي:</div>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => updateConfig({ daily_loss_action: 'HALT_NEW_ONLY' }, 'سيتم إيقاف الصفقات الجديدة فقط.')}
                className={`px-3.5 py-2 text-xs rounded-lg cursor-pointer min-h-[40px] text-center ${
                  config.daily_loss_action === 'HALT_NEW_ONLY'
                    ? 'bg-emerald-600 text-slate-950 font-bold'
                    : 'bg-slate-950 border border-slate-800 text-slate-300'
                }`}
              >
                إيقاف الدخول فقط والإبقاء على المفتوح
              </button>
              <button
                type="button"
                onClick={() => updateConfig({ daily_loss_action: 'HALT_AND_CLOSE_SYSTEM' }, 'سيتم إغلاق صفقات النظام فقط وحماية اليدوية.')}
                className={`px-3.5 py-2 text-xs rounded-lg cursor-pointer min-h-[40px] text-center ${
                  config.daily_loss_action === 'HALT_AND_CLOSE_SYSTEM'
                    ? 'bg-emerald-600 text-slate-950 font-bold'
                    : 'bg-slate-950 border border-slate-800 text-slate-300'
                }`}
              >
                إيقاف الدخول وإغلاق صفقات النظام
              </button>
            </div>
          </div>

          <div className="pt-3 border-t border-slate-800 text-xs text-slate-300 space-y-1.5 leading-relaxed">
            <div>
              بداية يوم الوسيط: <span className="font-mono-tabular">{prot.broker_day_start}</span>
            </div>
            <div>
              الخسارة المحتسبة اليوم:{' '}
              <span className="font-mono-tabular">
                ${prot.total_daily_loss.toFixed(2)} / ${config.daily_loss_limit_usd.toFixed(2)}
              </span>
            </div>
            <div>الحالة الحالية: {prot.is_halted ? 'متوقف إجبارياً' : 'نشط'}</div>
          </div>

          {prot.is_halted === 1 && (
            <button
              type="button"
              onClick={async () => {
                try {
                  await apiCall('POST', '/api/risk/reset-daily-loss', { confirm: true });
                  await onRefresh();
                  notify('تمت إعادة الضبط اليدوية بنجاح.');
                } catch (e: any) {
                  notify(e.message, true);
                }
              }}
              className="px-4 py-2.5 bg-red-600 hover:bg-red-500 text-white text-xs font-semibold rounded-lg cursor-pointer min-h-[40px]"
            >
              إعادة الضبط اليدوية واستئناف التداول
            </button>
          )}
        </section>
      </div>
    );
  }

  // trading_settings (Manual, Auto, PAPER TEST, Lot Settings, SL/TP)
  const submitManual = async (direction: 'BUY' | 'SELL') => {
    try {
      const res = await apiCall<any>('POST', '/api/trades/manual', {
        symbol: manSymbol,
        direction,
        entry_price: Number(manEntry),
        stop_loss: Number(manSl),
        take_profit: Number(manTp),
      });
      await onRefresh();
      notify(`تم تسجيل الأمر ${res.order_id} (${res.lot_size} Lot — مخاطرة $${res.risk_usd})`);
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  const entryNum = Number(manEntry) || 0;
  const slNum = Number(manSl) || 0;
  const tpNum = Number(manTp) || 0;
  const slDistance = Math.abs(entryNum - slNum);
  const tpDistance = Math.abs(tpNum - entryNum);
  const rrRatio = slDistance > 0 ? tpDistance / slDistance : 0;

  const subTabs: Array<{ id: typeof tradingTab; label: string }> = [
    { id: 'all', label: 'جميع الإعدادات' },
    { id: 'manual', label: 'الوضع اليدوي' },
    { id: 'auto', label: 'الوضع الآلي' },
    { id: 'paper', label: 'PAPER TEST' },
    { id: 'lot', label: 'إعدادات اللوت' },
    { id: 'sltp', label: 'وقف الخسارة وجني الأرباح' },
  ];

  const pendingSignals = signals.filter((s) => s.status === 'PENDING');

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 sm:flex sm:flex-wrap gap-1.5 p-1.5 bg-slate-900 border border-slate-800 rounded-xl w-full lg:w-fit">
        {subTabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTradingTab(t.id)}
            className={`px-3 py-2 text-xs font-medium rounded-lg cursor-pointer text-center min-h-[38px] ${
              tradingTab === t.id
                ? 'bg-emerald-600 text-slate-950 font-semibold'
                : 'text-slate-300 bg-slate-950/60 sm:bg-transparent hover:bg-slate-800 hover:text-slate-100'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* 1. Manual Mode */}
      {(tradingTab === 'all' || tradingTab === 'manual') && (
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-3">
            <div className="min-w-0 flex-1 space-y-0.5">
              <h2 className="text-base font-semibold text-slate-100 leading-snug">الوضع اليدوي والتنفيذ المباشر المحمي</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                لا ينفذ النظام أي صفقة تلقائياً في الوضع اليدوي؛ كما يحسب اللوت آلياً لأي أمر ترسله يدوياً.
              </p>
            </div>
            <button
              type="button"
              onClick={() => updateConfig({ trading_mode: 'MANUAL' }, 'تم تفعيل الوضع اليدوي.')}
              className={`px-4 py-2 text-xs rounded-lg cursor-pointer shrink-0 min-h-[40px] ${
                config.trading_mode === 'MANUAL'
                  ? 'bg-emerald-600 text-slate-950 font-bold'
                  : 'bg-slate-800 hover:bg-slate-700 text-slate-100'
              }`}
            >
              {config.trading_mode === 'MANUAL' ? 'الوضع اليدوي مفعّل' : 'تفعيل الوضع اليدوي'}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="space-y-1.5 min-w-0">
              <label className="block text-xs font-semibold text-slate-200">الزوج</label>
              <input
                value={manSymbol}
                onChange={(e) => setManSymbol(e.target.value)}
                dir="ltr"
                className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
              />
            </div>
            <div className="space-y-1.5 min-w-0">
              <label className="block text-xs font-semibold text-slate-200">سعر الدخول</label>
              <input
                value={manEntry}
                onChange={(e) => setManEntry(e.target.value)}
                dir="ltr"
                className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
              />
            </div>
            <div className="space-y-1.5 min-w-0">
              <label className="block text-xs font-semibold text-slate-200">وقف الخسارة (SL)</label>
              <input
                value={manSl}
                onChange={(e) => setManSl(e.target.value)}
                dir="ltr"
                className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
              />
            </div>
            <div className="space-y-1.5 min-w-0">
              <label className="block text-xs font-semibold text-slate-200">جني الأرباح (TP)</label>
              <input
                value={manTp}
                onChange={(e) => setManTp(e.target.value)}
                dir="ltr"
                className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => submitManual('BUY')}
              className="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[42px]"
            >
              تنفيذ شراء (BUY)
            </button>
            <button
              type="button"
              onClick={() => submitManual('SELL')}
              className="px-5 py-2.5 bg-red-600 hover:bg-red-500 text-white font-semibold text-xs rounded-lg cursor-pointer min-h-[42px]"
            >
              تنفيذ بيع (SELL)
            </button>
          </div>
        </section>
      )}

      {/* 2. Automatic Mode & Signal Approvals */}
      {(tradingTab === 'all' || tradingTab === 'auto') && (
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">الوضع الآلي واعتماد الإشارات</h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              الأوضاع متبادلة حصرياً لمنع تداخل التنفيذ بين الآلي واليدوي.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => updateConfig({ trading_mode: 'AUTO_EXECUTION' }, 'تم تفعيل التنفيذ الآلي الكامل.')}
              className={`p-4 rounded-xl border text-right space-y-1 cursor-pointer min-w-0 ${
                config.trading_mode === 'AUTO_EXECUTION'
                  ? 'bg-emerald-950/30 border-emerald-500/70'
                  : 'bg-slate-950 border-slate-800 hover:border-slate-700'
              }`}
            >
              <div className="text-sm font-semibold text-slate-100 leading-snug">التنفيذ الآلي الكامل (AUTO EXECUTION)</div>
              <p className="text-xs text-slate-400 leading-relaxed">
                تنفيذ صفقات SMC المؤكدة آلياً وفق إدارة المخاطر وحد الخسارة اليومية.
              </p>
            </button>

            <button
              type="button"
              onClick={() =>
                updateConfig({ trading_mode: 'AUTO_SIGNALS_WITH_APPROVAL' }, 'تم تفعيل وضع الإشارات بموافقة.')
              }
              className={`p-4 rounded-xl border text-right space-y-1 cursor-pointer min-w-0 ${
                config.trading_mode === 'AUTO_SIGNALS_WITH_APPROVAL'
                  ? 'bg-emerald-950/30 border-emerald-500/70'
                  : 'bg-slate-950 border-slate-800 hover:border-slate-700'
              }`}
            >
              <div className="text-sm font-semibold text-slate-100 leading-snug">إشارات آلية بموافقة المستخدم</div>
              <p className="text-xs text-slate-400 leading-relaxed">
                تُرسل الفرصة للاعتماد من الواجهة أو واتساب ولا تُنفذ قبل موافقتك.
              </p>
            </button>
          </div>

          <div className="pt-2 border-t border-slate-800 space-y-2">
            <div className="text-xs font-semibold text-slate-200">
              الإشارات المعلقة بانتظار الاعتماد (<span className="font-mono-tabular">{pendingSignals.length}</span>)
            </div>
            {pendingSignals.length === 0 ? (
              <p className="text-xs text-slate-400">لا توجد إشارات معلقة حالياً.</p>
            ) : (
              <div className="divide-y divide-slate-800">
                {pendingSignals.map((s) => (
                  <div key={s.signal_id} className="py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="text-slate-200 min-w-0 break-words">
                      <span className="font-mono-tabular">
                        {s.symbol} · {s.direction} · Score {s.score}/100 · {s.entry_price}
                      </span>
                    </span>
                    <div className="flex flex-wrap gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await apiCall('POST', `/api/signals/${s.signal_id}/approve`, {});
                            await onRefresh();
                            notify(`تم اعتماد ${s.signal_id}`);
                          } catch (e: any) {
                            notify(e.message, true);
                          }
                        }}
                        className="px-3 py-1.5 bg-emerald-600 text-slate-950 font-semibold rounded-md cursor-pointer min-h-[36px]"
                      >
                        موافقة
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await apiCall('POST', `/api/signals/${s.signal_id}/reject`, {});
                            await onRefresh();
                            notify(`تم رفض ${s.signal_id}`);
                          } catch (e: any) {
                            notify(e.message, true);
                          }
                        }}
                        className="px-3 py-1.5 bg-slate-800 text-slate-200 rounded-md cursor-pointer min-h-[36px]"
                      >
                        رفض
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      )}

      {/* 3. PAPER TEST Isolation */}
      {(tradingTab === 'all' || tradingTab === 'paper') && (
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="space-y-1 min-w-0 flex-1">
              <h2 className="text-base font-semibold text-slate-100 leading-snug">بيئة الاختبار المعزولة (PAPER TEST)</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                يبقى التداول الحقيقي معطلاً بعد التثبيت؛ ولا يُسمح بتفعيله إلا بعد التحقق من ربط حساب MT5 التجريبي وتأكيد المستخدم.
              </p>
            </div>
            <div className="flex flex-wrap gap-2.5 shrink-0">
              <button
                type="button"
                onClick={() => updateConfig({ paper_test_mode: true }, 'تم تفعيل بيئة PAPER TEST المعزولة.')}
                className={`px-4 py-2 text-xs rounded-lg cursor-pointer min-h-[40px] ${
                  config.paper_test_mode
                    ? 'bg-emerald-600 text-slate-950 font-bold'
                    : 'bg-slate-800 text-slate-200'
                }`}
              >
                PAPER TEST (معزول)
              </button>
              <button
                type="button"
                onClick={() =>
                  updateConfig(
                    { live_trading_enabled: true, explicit_live_confirmation: true },
                    'تم تفعيل وضع التداول الحقيقي.'
                  )
                }
                className={`px-4 py-2 text-xs rounded-lg cursor-pointer min-h-[40px] ${
                  !config.paper_test_mode && config.live_trading_enabled
                    ? 'bg-red-600 text-white font-bold'
                    : 'bg-slate-950 border border-slate-800 text-slate-300'
                }`}
              >
                التداول الحقيقي (LIVE)
              </button>
            </div>
          </div>
        </section>
      )}

      {/* 4. Lot Settings */}
      {(tradingTab === 'all' || tradingTab === 'lot') && (
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">إعدادات حساب حجم اللوت (Lot Sizing)</h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              يُشتق اللوت آلياً من مبلغ المخاطرة (<span className="font-mono-tabular">${config.risk_amount_usd}</span>) ومسافة وقف الخسارة وقيمة النقطة لدى الوسيط، وتُرفض الصفقة إذا كان اللوت أقل من الحد الأدنى (volume_min).
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div className="p-3.5 bg-slate-950 border border-slate-800 rounded-lg space-y-1 min-w-0">
              <div className="text-slate-400">مبلغ المخاطرة المرجعي لحساب اللوت</div>
              <div className="font-mono-tabular font-bold text-slate-100">${config.risk_amount_usd.toFixed(2)} USD</div>
            </div>
            <div className="p-3.5 bg-slate-950 border border-slate-800 rounded-lg space-y-2 min-w-0">
              <label className="block text-slate-300 font-semibold">أقصى سبريد مسموح به قبل التنفيذ (نقطة)</label>
              <div className="flex flex-wrap gap-2">
                <input
                  type="number"
                  value={maxSpreadInput}
                  onChange={(e) => setMaxSpreadInput(e.target.value)}
                  dir="ltr"
                  className="w-28 min-w-0 px-3 py-1.5 bg-slate-900 border border-slate-800 rounded-md font-mono-tabular text-slate-100 min-h-[38px]"
                />
                <button
                  type="button"
                  onClick={() => updateConfig({ max_spread_points: Number(maxSpreadInput) }, 'تم تحديث فلتر السبريد.')}
                  className="px-3.5 py-1.5 bg-emerald-600 text-slate-950 font-semibold rounded-md cursor-pointer min-h-[38px]"
                >
                  حفظ
                </button>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* 5. SL / TP Structural Rules & Calculator */}
      {(tradingTab === 'all' || tradingTab === 'sltp') && (
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">وقف الخسارة وجني الأرباح (SL / TP)</h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              تُحدد مستويات وقف الخسارة هيكلياً خلف آخر قاع/قمة أو كتلة أوامر (OB) ولا تُرسل أي صفقة دون التحقق من نسبة العائد إلى المخاطرة.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div className="p-3.5 bg-slate-950 border border-slate-800 rounded-lg space-y-1 min-w-0">
              <div className="text-slate-400">مسافة وقف الخسارة (SL)</div>
              <div className="text-sm font-bold text-slate-100 font-mono-tabular">{slDistance.toFixed(5)}</div>
            </div>
            <div className="p-3.5 bg-slate-950 border border-slate-800 rounded-lg space-y-1 min-w-0">
              <div className="text-slate-400">مسافة جني الأرباح (TP)</div>
              <div className="text-sm font-bold text-slate-100 font-mono-tabular">{tpDistance.toFixed(5)}</div>
            </div>
            <div className="p-3.5 bg-slate-950 border border-slate-800 rounded-lg space-y-1 min-w-0">
              <div className="text-slate-400">نسبة العائد إلى المخاطرة (R:R)</div>
              <div className={`text-sm font-bold font-mono-tabular ${rrRatio >= 1.5 ? 'text-emerald-400' : 'text-amber-400'}`}>
                1 : {rrRatio.toFixed(2)}
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  );
};
