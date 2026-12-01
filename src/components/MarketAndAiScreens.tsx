import React, { useCallback, useEffect, useState } from 'react';
import type {
  ConnectionsStatusPayload,
  DashboardPayload,
  MarketSymbolRecord,
  SignalRecord,
} from '../types';

interface MarketAndAiScreensProps {
  screen: 'ai_engine' | 'market_analysis' | 'market_watch';
  dashboard: DashboardPayload;
  connections: ConnectionsStatusPayload | null;
  signals: SignalRecord[];
  apiCall: <T = unknown>(method: string, path: string, body?: unknown) => Promise<T>;
  onRefresh: () => Promise<void>;
  onConnectionsLoaded: (data: ConnectionsStatusPayload) => void;
  notify: (msg: string, isError?: boolean) => void;
}

const SAMPLE_BULLISH_SMC_CANDLES = {
  htf_candles: Array.from({ length: 20 }, (_, i) => {
    const base = 1.08 + i * 0.0008;
    return {
      timestamp: `2026-11-28T${String(i).padStart(2, '0')}:00:00Z`,
      open: Number(base.toFixed(5)),
      high: Number((base + 0.0012).toFixed(5)),
      low: Number((base - 0.0005).toFixed(5)),
      close: Number((base + 0.0009).toFixed(5)),
      volume: 1200,
    };
  }),
  ltf_candles: [
    { timestamp: '2026-11-29T04:00:00Z', open: 1.0900, high: 1.0908, low: 1.0890, close: 1.0894, volume: 300 },
    { timestamp: '2026-11-29T04:15:00Z', open: 1.0894, high: 1.0898, low: 1.0875, close: 1.0878, volume: 320 },
    { timestamp: '2026-11-29T04:30:00Z', open: 1.0878, high: 1.0882, low: 1.0865, close: 1.0868, volume: 290 },
    { timestamp: '2026-11-29T04:45:00Z', open: 1.0868, high: 1.0895, low: 1.0866, close: 1.0892, volume: 410 },
    { timestamp: '2026-11-29T05:00:00Z', open: 1.0892, high: 1.0902, low: 1.0884, close: 1.0888, volume: 280 },
    { timestamp: '2026-11-29T05:15:00Z', open: 1.0888, high: 1.0890, low: 1.0860, close: 1.0864, volume: 350 },
    { timestamp: '2026-11-29T05:30:00Z', open: 1.0864, high: 1.0867, low: 1.0850, close: 1.0854, volume: 310 },
    { timestamp: '2026-11-29T05:45:00Z', open: 1.0854, high: 1.0880, low: 1.0852, close: 1.0876, volume: 390 },
    { timestamp: '2026-11-29T06:00:00Z', open: 1.0876, high: 1.0886, low: 1.0870, close: 1.0874, volume: 260 },
    { timestamp: '2026-11-29T06:15:00Z', open: 1.0874, high: 1.0876, low: 1.0846, close: 1.0858, volume: 480 },
    { timestamp: '2026-11-29T06:30:00Z', open: 1.0858, high: 1.0895, low: 1.0856, close: 1.0892, volume: 620 },
    { timestamp: '2026-11-29T06:45:00Z', open: 1.0892, high: 1.0920, low: 1.0888, close: 1.0916, volume: 700 },
    { timestamp: '2026-11-29T07:00:00Z', open: 1.0916, high: 1.0925, low: 1.0896, close: 1.0902, volume: 400 },
    { timestamp: '2026-11-29T07:15:00Z', open: 1.0902, high: 1.0905, low: 1.0880, close: 1.0884, volume: 380 },
    { timestamp: '2026-11-29T07:30:00Z', open: 1.0884, high: 1.0888, low: 1.0872, close: 1.0876, volume: 310 },
    { timestamp: '2026-11-29T07:45:00Z', open: 1.0876, high: 1.0882, low: 1.0844, close: 1.0862, volume: 540 },
    { timestamp: '2026-11-29T08:00:00Z', open: 1.0862, high: 1.0878, low: 1.0859, close: 1.0875, volume: 490 },
    { timestamp: '2026-11-29T08:15:00Z', open: 1.0875, high: 1.0892, low: 1.0872, close: 1.0890, volume: 510 },
    { timestamp: '2026-11-29T08:30:00Z', open: 1.0890, high: 1.0898, low: 1.0868, close: 1.0872, volume: 370 },
    { timestamp: '2026-11-29T08:45:00Z', open: 1.0872, high: 1.0896, low: 1.0866, close: 1.0894, volume: 590 },
  ],
};

export const MarketAndAiScreens: React.FC<MarketAndAiScreensProps> = ({
  screen,
  dashboard,
  connections,
  signals,
  apiCall,
  onRefresh,
  onConnectionsLoaded,
  notify,
}) => {
  const { config } = dashboard;

  // AI Engine state
  const [minScoreInput, setMinScoreInput] = useState(String(config.min_signal_score));
  const [aiTestMsg, setAiTestMsg] = useState<{ ok: boolean; text: string } | null>(null);

  // Market Analysis state
  const [analysisSymbol, setAnalysisSymbol] = useState(config.monitored_pairs[0] || 'EURUSD');
  const [candlesJson, setCandlesJson] = useState(JSON.stringify(SAMPLE_BULLISH_SMC_CANDLES, null, 2));
  const [analysisOutput, setAnalysisOutput] = useState<any>(null);
  const [activeSmcPillar, setActiveSmcPillar] = useState<
    'liquidity' | 'bos' | 'choch' | 'ob' | 'fvg' | 'pd'
  >('liquidity');
  const [geminiExplanation, setGeminiExplanation] = useState<string | null>(null);
  const [explainingGemini, setExplainingGemini] = useState(false);

  // Market Watch state
  const [marketSymbols, setMarketSymbols] = useState<MarketSymbolRecord[]>([]);
  const [marketMt5Connected, setMarketMt5Connected] = useState(false);
  const [loadingMarkets, setLoadingMarkets] = useState(false);
  const [pairsInput, setPairsInput] = useState(config.monitored_pairs.join(', '));
  const [maxSpreadInput, setMaxSpreadInput] = useState(String(config.max_spread_points));

  useEffect(() => {
    setMinScoreInput(String(config.min_signal_score));
    setPairsInput(config.monitored_pairs.join(', '));
    setMaxSpreadInput(String(config.max_spread_points));
  }, [config.min_signal_score, config.monitored_pairs, config.max_spread_points]);

  const loadMarkets = useCallback(async () => {
    setLoadingMarkets(true);
    try {
      const res = await apiCall<{
        mt5_connected: boolean;
        symbols: MarketSymbolRecord[];
      }>('GET', '/api/markets/symbols');
      setMarketSymbols(res.symbols || []);
      setMarketMt5Connected(Boolean(res.mt5_connected));
    } catch (e: any) {
      notify(e.message, true);
    } finally {
      setLoadingMarkets(false);
    }
  }, [apiCall, notify]);

  useEffect(() => {
    if (screen === 'market_watch') {
      loadMarkets();
    }
  }, [screen, loadMarkets]);

  if (screen === 'ai_engine') {
    const testGemini = async () => {
      try {
        const res = await apiCall<{
          ok: boolean;
          message: string;
          connections: ConnectionsStatusPayload;
        }>('POST', '/api/connections/gemini/test', {});
        onConnectionsLoaded(res.connections);
        setAiTestMsg({ ok: res.ok, text: res.message });
        notify(res.message, !res.ok);
      } catch (e: any) {
        notify(e.message, true);
      }
    };

    const saveScore = async () => {
      try {
        await apiCall('PUT', '/api/config', { min_signal_score: Number(minScoreInput) });
        await onRefresh();
        notify('تم تحديث الحد الأدنى لتقييم إشارات محرك SMC.');
      } catch (e: any) {
        notify(e.message, true);
      }
    };

    return (
      <div className="space-y-6">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4 min-w-0">
            <div className="border-b border-slate-800 pb-3 space-y-1">
              <h2 className="text-base font-semibold text-slate-100 leading-snug">
                محرك تحليل SMC والذكاء الاصطناعي المساعد
              </h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                يعتمد التداول كلياً على منطق Smart Money Concepts دون أي مؤشرات تقليدية، بينما يقتصر دور Gemini على التفسير الاستشاري فقط.
              </p>
            </div>

            <div className="divide-y divide-slate-800 text-xs text-slate-300">
              <div className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <span className="text-slate-400">نموذج التفسير الاستشاري</span>
                <span className="font-mono-tabular text-slate-100">
                  {connections?.gemini.model || 'gemini-4-hydrogen'}
                </span>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <span className="text-slate-400">حالة مفتاح Gemini</span>
                <span className={connections?.gemini.configured ? 'text-emerald-400 font-semibold' : 'text-amber-400 font-semibold'}>
                  {connections?.gemini.configured ? 'محفوظ في الخزنة المشفرة' : 'غير مضبوط'}
                </span>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <span className="text-slate-400">صلاحية تعديل المخاطر واللوت</span>
                <span className="text-red-300 font-semibold">معطلة كلياً (حماية صارمة)</span>
              </div>
            </div>

            {(aiTestMsg || connections?.gemini.last_test) && (
              <div
                className={`p-3.5 rounded-lg border text-xs leading-relaxed break-words ${
                  (aiTestMsg?.ok ?? connections?.gemini.last_test?.ok)
                    ? 'bg-emerald-950/40 border-emerald-800 text-emerald-200'
                    : 'bg-amber-950/40 border-amber-800 text-amber-200'
                }`}
              >
                {aiTestMsg?.text || connections?.gemini.last_test?.message}
              </div>
            )}

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={testGemini}
                className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[40px]"
              >
                اختبار اتصال Gemini
              </button>
            </div>
          </section>

          <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4 min-w-0">
            <div className="border-b border-slate-800 pb-3 space-y-1">
              <h2 className="text-base font-semibold text-slate-100 leading-snug">معيار قبول الإشارة الهيكلية</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                لا يولد المحرك أي صفقة على إشارة واحدة غير مؤكدة؛ يشترط تحقق التقييم الهيكلي الأدنى وتوافق الإطار الأعلى.
              </p>
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-200">
                الحد الأدنى لتقييم الإشارة (بين 40 و 95)
              </label>
              <p className="text-xs text-slate-400 leading-relaxed">
                رفع القيمة يقلل عدد الصفقات ويحصرها في الإعدادات الأعلى تأكيداً.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <input
                  type="number"
                  min={40}
                  max={95}
                  value={minScoreInput}
                  onChange={(e) => setMinScoreInput(e.target.value)}
                  dir="ltr"
                  className="w-32 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-sm font-mono-tabular text-slate-100 min-h-[44px]"
                />
                <button
                  type="button"
                  onClick={saveScore}
                  className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[44px]"
                >
                  حفظ الحد الأدنى
                </button>
              </div>
            </div>
          </section>
        </div>
      </div>
    );
  }

  if (screen === 'market_analysis') {
    const runAnalysis = async () => {
      try {
        const parsed = JSON.parse(candlesJson);
        const res = await apiCall<any>('POST', '/api/smc/analyze', {
          symbol: analysisSymbol,
          ltf_timeframe: 'M15',
          htf_timeframe: 'H1',
          ltf_candles: parsed.ltf_candles,
          htf_candles: parsed.htf_candles,
          persist_signal: true,
        });
        setAnalysisOutput(res);
        setGeminiExplanation(null);
        await onRefresh();
        notify(
          res.signal
            ? `تم اكتشاف إشارة SMC مؤكدة (${res.signal.signal_id})`
            : 'اكتمل التحليل: لا توجد فرصة مستوفية لكل شروط التأكيد حالياً.'
        );
      } catch (e: any) {
        notify(e.message, true);
      }
    };

    const ltf = analysisOutput?.analysis?.ltf;
    const structureEvents: any[] = ltf?.structure_events || [];
    const bosEvents = structureEvents.filter((e) => String(e.event_type || '').toUpperCase().includes('BOS'));
    const chochEvents = structureEvents.filter((e) => String(e.event_type || '').toUpperCase().includes('CHOCH'));
    const sweeps: any[] = ltf?.sweeps || [];
    const liquidityZones: any[] = ltf?.liquidity_zones || [];
    const orderBlocks: any[] = ltf?.order_blocks || [];
    const fvgs: any[] = ltf?.fvgs || [];
    const pd = ltf?.premium_discount;

    const smcPillars: Array<{ id: 'liquidity' | 'bos' | 'choch' | 'ob' | 'fvg' | 'pd'; label: string; count: string }> = [
      { id: 'liquidity', label: 'Liquidity', count: String(liquidityZones.length + sweeps.length) },
      { id: 'bos', label: 'BOS', count: String(bosEvents.length) },
      { id: 'choch', label: 'CHOCH', count: String(chochEvents.length) },
      { id: 'ob', label: 'Order Blocks', count: String(orderBlocks.length) },
      { id: 'fvg', label: 'Fair Value Gaps', count: String(fvgs.length) },
      { id: 'pd', label: 'Premium & Discount', count: pd?.current_zone || '-' },
    ];

    return (
      <div className="space-y-6">
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">تشغيل التحليل الهيكلي (HTF + LTF)</h2>
            <p className="text-xs text-slate-400 leading-relaxed break-words">
              في وضع الاتصال الحي يرسل خبير MetaTrader 5 الشموع المغلقة تلقائياً إلى{' '}
              <span className="font-mono-tabular text-slate-300">/api/mt5-bridge/candles</span>، ويمكنك هنا اختبار التحليل يدوياً ببيانات شموع حقيقية.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              value={analysisSymbol}
              onChange={(e) => setAnalysisSymbol(e.target.value)}
              dir="ltr"
              className="px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
            >
              {config.monitored_pairs.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={runAnalysis}
              className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[44px]"
            >
              تشغيل تحليل SMC عبر الخادم
            </button>
          </div>

          <textarea
            value={candlesJson}
            onChange={(e) => setCandlesJson(e.target.value)}
            rows={7}
            dir="ltr"
            className="w-full p-3 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono text-slate-300 focus:outline-none focus:border-emerald-500"
          />
        </section>

        {/* 6 SMC Pillars Breakdown */}
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">مكونات تحليل Smart Money Concepts</h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              اختر المكون لعرض نتائجه التفصيلية المستخرجة من خادم التحليل.
            </p>
          </div>

          <div className="grid grid-cols-2 sm:flex sm:flex-wrap gap-2">
            {smcPillars.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setActiveSmcPillar(p.id)}
                className={`px-3 py-2 text-xs font-medium rounded-lg transition-colors cursor-pointer text-center min-h-[40px] ${
                  activeSmcPillar === p.id
                    ? 'bg-emerald-600 text-slate-950 font-semibold'
                    : 'bg-slate-950 border border-slate-800 text-slate-300 hover:text-slate-100'
                }`}
              >
                <span className="font-mono-tabular">
                  {p.label} ({p.count})
                </span>
              </button>
            ))}
          </div>

          {!analysisOutput ? (
            <p className="text-xs text-slate-400 py-2 leading-relaxed">
              شغّل تحليل SMC أولاً لعرض مستويات السيولة، الكسور الهيكلية، كتل الأوامر، فجوات السعر، ونطاق الخصم والعلاوة.
            </p>
          ) : (
            <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg text-xs text-slate-300 space-y-2 leading-relaxed">
              {activeSmcPillar === 'liquidity' && (
                <>
                  <div className="font-semibold text-slate-100">مناطق السيولة وسحب السيولة (EQH / EQL / Sweeps)</div>
                  <div>
                    مناطق السيولة المكتشفة: <span className="font-mono-tabular">{liquidityZones.length}</span> · عمليات السحب:{' '}
                    <span className="font-mono-tabular">{sweeps.length}</span>
                  </div>
                  {sweeps.slice(0, 5).map((sw, idx) => (
                    <div key={idx} className="text-slate-400 font-mono-tabular break-all">
                      {sw.direction || sw.sweep_type} @ {sw.swept_level} · {sw.timestamp}
                    </div>
                  ))}
                </>
              )}
              {activeSmcPillar === 'bos' && (
                <>
                  <div className="font-semibold text-slate-100">كسر الهيكل السعري (Break of Structure - BOS)</div>
                  <div>
                    الأحداث المكتشفة: <span className="font-mono-tabular">{bosEvents.length}</span> · الاتجاه العام:{' '}
                    <span className="font-mono-tabular">{ltf?.bias}</span>
                  </div>
                  {bosEvents.slice(0, 5).map((ev, idx) => (
                    <div key={idx} className="text-slate-400 font-mono-tabular break-all">
                      {ev.event_type} ({ev.direction}) @ {ev.broken_level}
                    </div>
                  ))}
                </>
              )}
              {activeSmcPillar === 'choch' && (
                <>
                  <div className="font-semibold text-slate-100">تغير الطابع السعري (Change of Character - CHoCH)</div>
                  <div>
                    الأحداث المكتشفة: <span className="font-mono-tabular">{chochEvents.length}</span>
                  </div>
                  {chochEvents.slice(0, 5).map((ev, idx) => (
                    <div key={idx} className="text-slate-400 font-mono-tabular break-all">
                      {ev.event_type} ({ev.direction}) @ {ev.broken_level}
                    </div>
                  ))}
                </>
              )}
              {activeSmcPillar === 'ob' && (
                <>
                  <div className="font-semibold text-slate-100">كتل الأوامر المؤسسية (Order Blocks)</div>
                  <div>
                    الكتل الصالحة: <span className="font-mono-tabular">{orderBlocks.length}</span>
                  </div>
                  {orderBlocks.slice(0, 5).map((ob, idx) => (
                    <div key={idx} className="text-slate-400">
                      <span className="font-mono-tabular">{ob.direction} OB</span> · من{' '}
                      <span className="font-mono-tabular">{ob.low}</span> إلى{' '}
                      <span className="font-mono-tabular">{ob.high}</span>
                    </div>
                  ))}
                </>
              )}
              {activeSmcPillar === 'fvg' && (
                <>
                  <div className="font-semibold text-slate-100">فجوات القيمة العادلة (Fair Value Gaps - FVG)</div>
                  <div>
                    الفجوات المكتشفة: <span className="font-mono-tabular">{fvgs.length}</span>
                  </div>
                  {fvgs.slice(0, 5).map((fvg, idx) => (
                    <div key={idx} className="text-slate-400 font-mono-tabular break-all">
                      {fvg.direction} FVG · {fvg.low} - {fvg.high}
                    </div>
                  ))}
                </>
              )}
              {activeSmcPillar === 'pd' && (
                <>
                  <div className="font-semibold text-slate-100">منطقة العلاوة والخصم (Premium & Discount)</div>
                  <div>
                    النطاق الحالي: <span className="font-mono-tabular">{pd?.current_zone || '-'}</span>
                  </div>
                  <div>
                    نقطة التوازن (Equilibrium 50%):{' '}
                    <span className="font-mono-tabular">{pd?.equilibrium ?? '-'}</span>
                  </div>
                  <div>
                    القمة المرجعية: <span className="font-mono-tabular">{pd?.swing_high ?? '-'}</span> · القاع المرجعي:{' '}
                    <span className="font-mono-tabular">{pd?.swing_low ?? '-'}</span>
                  </div>
                </>
              )}
            </div>
          )}

          {analysisOutput && (
            <div className="pt-4 border-t border-slate-800 space-y-3">
              <div className="text-sm font-semibold text-slate-100">قرار الإشارة والتأكيد</div>
              {analysisOutput.signal ? (
                <div className="text-xs text-emerald-300 space-y-1.5 leading-relaxed">
                  <div>
                    <span className="font-mono-tabular">
                      {analysisOutput.signal.signal_id} · {analysisOutput.signal.direction}
                    </span>{' '}
                    · التقييم <span className="font-mono-tabular">{analysisOutput.signal.score}/100</span>
                  </div>
                  <div>
                    دخول: <span className="font-mono-tabular">{analysisOutput.signal.entry_price}</span> · SL:{' '}
                    <span className="font-mono-tabular">{analysisOutput.signal.stop_loss}</span> · TP:{' '}
                    <span className="font-mono-tabular">{analysisOutput.signal.take_profit}</span> (R:R{' '}
                    <span className="font-mono-tabular">{analysisOutput.signal.risk_reward}</span>)
                  </div>
                  <div className="text-slate-300 break-words">{analysisOutput.signal.reason_summary}</div>
                </div>
              ) : (
                <p className="text-xs text-slate-400 leading-relaxed">
                  لم تكتمل شروط التأكيد المتعدد (لا يفتح النظام صفقة على إشارة منفردة غير مؤكدة).
                </p>
              )}

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  disabled={explainingGemini}
                  onClick={async () => {
                    setExplainingGemini(true);
                    try {
                      const res = await apiCall<{ explanation: string }>('POST', '/api/connections/gemini/explain-smc', {
                        symbol: analysisSymbol,
                        analysis: analysisOutput.analysis,
                        signal: analysisOutput.signal,
                      });
                      setGeminiExplanation(res.explanation);
                    } catch (e: any) {
                      notify(e.message, true);
                    } finally {
                      setExplainingGemini(false);
                    }
                  }}
                  className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-xs text-sky-300 rounded-lg cursor-pointer min-h-[40px] text-center"
                >
                  {explainingGemini ? 'جارٍ التفسير...' : 'تفسير بنية SMC عبر Gemini (استشاري فقط)'}
                </button>
              </div>
              {geminiExplanation && (
                <p className="text-xs text-slate-300 leading-relaxed whitespace-pre-line p-3.5 bg-slate-950 border border-slate-800 rounded-lg break-words">
                  {geminiExplanation}
                </p>
              )}
            </div>
          )}
        </section>

        {/* Recent / Pending Signals */}
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">
              سجل الإشارات المكتشفة (<span className="font-mono-tabular">{signals.length}</span>)
            </h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              الإشارات الصادرة من محرك SMC وإجراءات الموافقة أو الرفض.
            </p>
          </div>
          {signals.length === 0 ? (
            <p className="text-xs text-slate-400">لا توجد إشارات مسجلة بعد.</p>
          ) : (
            <div className="divide-y divide-slate-800">
              {signals.slice(0, 10).map((s) => (
                <div key={s.signal_id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="space-y-1 min-w-0 flex-1">
                    <div className="text-sm font-semibold text-slate-100 leading-snug break-words">
                      <span className="font-mono-tabular">
                        {s.symbol} · {s.direction}
                      </span>{' '}
                      · التقييم <span className="font-mono-tabular">{s.score}/100</span> ·{' '}
                      <span className="font-mono-tabular">{s.status}</span>
                    </div>
                    <div className="text-xs text-slate-400 leading-relaxed break-words">
                      <span className="font-mono-tabular">{s.signal_id}</span> · دخول{' '}
                      <span className="font-mono-tabular">{s.entry_price}</span> · SL{' '}
                      <span className="font-mono-tabular">{s.stop_loss}</span> · TP{' '}
                      <span className="font-mono-tabular">{s.take_profit}</span>
                    </div>
                  </div>
                  {s.status === 'PENDING' && (
                    <div className="flex flex-wrap gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await apiCall('POST', `/api/signals/${s.signal_id}/approve`, {});
                            await onRefresh();
                            notify(`تم اعتماد وتنفيذ ${s.signal_id}`);
                          } catch (e: any) {
                            notify(e.message, true);
                          }
                        }}
                        className="px-3.5 py-2 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[38px]"
                      >
                        موافقة وتنفيذ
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
                        className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs rounded-lg cursor-pointer min-h-[38px]"
                      >
                        رفض
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    );
  }

  // market_watch
  const saveWatchSettings = async () => {
    try {
      const cleanPairs = pairsInput
        .split(',')
        .map((s) => s.trim().toUpperCase())
        .filter(Boolean);
      await apiCall('PUT', '/api/config', {
        monitored_pairs: cleanPairs,
        max_spread_points: Number(maxSpreadInput),
      });
      await onRefresh();
      await loadMarkets();
      notify('تم حفظ الأزواج المراقبة والحد الأقصى للسبريد.');
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  return (
    <div className="space-y-6">
      <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-3">
          <div className="min-w-0 flex-1 space-y-0.5">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">
              مراقبة الأسواق والأسعار الحية من MetaTrader 5
            </h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              تعرض فقط الأسعار والمواصفات الحقيقية المستلمة من خبير MT5 دون أي أسعار افتراضية.
            </p>
          </div>
          <button
            type="button"
            onClick={loadMarkets}
            className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-xs text-slate-100 rounded-lg cursor-pointer shrink-0 min-h-[40px]"
          >
            تحديث الأسعار
          </button>
        </div>

        <div className="text-xs text-slate-300 leading-relaxed">
          حالة البث الحي من MT5:{' '}
          <span className={marketMt5Connected ? 'text-emerald-400 font-semibold' : 'text-amber-400 font-semibold'}>
            {marketMt5Connected ? 'متصل ويستقبل البيانات' : 'غير متصل — بانتظار اتصال الخبير الآلي'}
          </span>
        </div>

        {loadingMarkets ? (
          <p className="text-xs text-slate-400">جارٍ تحميل مواصفات الأزواج...</p>
        ) : marketSymbols.length === 0 ? (
          <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg text-xs text-slate-400 leading-relaxed">
            لم يستلم الخادم تغذية أسعار من MetaTrader 5 بعد. بمجرد تشغيل الخبير الآلي{' '}
            <span className="font-mono-tabular text-slate-300">SMC_Brain_AI.mq5</span> ستظهر هنا أسعار Bid / Ask والسبريد وشروط اللوت الحقيقية.
          </div>
        ) : (
          <>
            {/* Desktop Table */}
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-xs text-right">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="p-3">الزوج</th>
                    <th className="p-3">Bid</th>
                    <th className="p-3">Ask</th>
                    <th className="p-3">السبريد (نقطة)</th>
                    <th className="p-3">أقل / أقصى لوت</th>
                    <th className="p-3">قيمة التيك</th>
                    <th className="p-3">آخر تحديث</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {marketSymbols.map((s) => (
                    <tr key={s.symbol} className="hover:bg-slate-800/40">
                      <td className="p-3 font-semibold text-slate-100 font-mono-tabular">{s.symbol}</td>
                      <td className="p-3 font-mono-tabular">{s.bid.toFixed(s.digits)}</td>
                      <td className="p-3 font-mono-tabular">{s.ask.toFixed(s.digits)}</td>
                      <td className="p-3 font-mono-tabular">{s.spread_points}</td>
                      <td className="p-3 font-mono-tabular">
                        {s.volume_min} / {s.volume_max}
                      </td>
                      <td className="p-3 font-mono-tabular">${s.tick_value}</td>
                      <td className="p-3 text-slate-400 font-mono-tabular">{s.updated_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Mobile Cards */}
            <div className="md:hidden space-y-3">
              {marketSymbols.map((s) => (
                <div key={s.symbol} className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 font-bold text-slate-100">
                    <span className="font-mono-tabular">{s.symbol}</span>
                    <span>
                      السبريد: <span className="font-mono-tabular">{s.spread_points}</span>
                    </span>
                  </div>
                  <div className="text-slate-300">
                    Bid: <span className="font-mono-tabular">{s.bid.toFixed(s.digits)}</span> · Ask:{' '}
                    <span className="font-mono-tabular">{s.ask.toFixed(s.digits)}</span>
                  </div>
                  <div className="text-slate-400">
                    اللوت: <span className="font-mono-tabular">{s.volume_min} - {s.volume_max}</span>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </section>

      <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
        <div className="border-b border-slate-800 pb-3 space-y-1">
          <h2 className="text-base font-semibold text-slate-100 leading-snug">إعدادات قائمة المراقبة وفلتر السبريد</h2>
          <p className="text-xs text-slate-400 leading-relaxed">
            تحديد الأزواج التي يحللها المحرك ومنع التنفيذ إذا تجاوز السبريد الحد المسموح.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="space-y-1.5 min-w-0">
            <label className="block text-xs font-semibold text-slate-200">الأزواج المراقبة (مفصولة بفاصلة)</label>
            <input
              value={pairsInput}
              onChange={(e) => setPairsInput(e.target.value)}
              dir="ltr"
              className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
            />
          </div>
          <div className="space-y-1.5 min-w-0">
            <label className="block text-xs font-semibold text-slate-200">الحد الأقصى للسبريد (Points)</label>
            <input
              type="number"
              min={1}
              max={500}
              value={maxSpreadInput}
              onChange={(e) => setMaxSpreadInput(e.target.value)}
              dir="ltr"
              className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
            />
          </div>
        </div>

        <button
          type="button"
          onClick={saveWatchSettings}
          className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[40px]"
        >
          حفظ إعدادات المراقبة
        </button>
      </section>
    </div>
  );
};
