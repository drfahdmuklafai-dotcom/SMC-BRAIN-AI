import React from 'react';
import {
  Activity,
  Bot,
  CandlestickChart,
  Cpu,
  Link2,
  PlugZap,
  ShieldAlert,
  TrendingUp,
} from 'lucide-react';
import type {
  ConnectionsStatusPayload,
  DashboardPayload,
  ScreenId,
  SignalRecord,
  TradeRecord,
} from '../types';

interface DashboardScreenProps {
  dashboard: DashboardPayload;
  connections: ConnectionsStatusPayload | null;
  signals: SignalRecord[];
  openTrades: TradeRecord[];
  closedTrades: TradeRecord[];
  apiCall: <T = unknown>(method: string, path: string, body?: unknown) => Promise<T>;
  onRefresh: () => Promise<void>;
  onNavigate: (id: ScreenId) => void;
  notify: (msg: string, isError?: boolean) => void;
}

const TRADING_MODE_LABELS: Record<string, string> = {
  MANUAL: 'الوضع اليدوي (MANUAL)',
  AUTO_EXECUTION: 'التنفيذ الآلي (AUTO EXECUTION)',
  AUTO_SIGNALS_WITH_APPROVAL: 'إشارات بموافقة (APPROVAL)',
};

export const DashboardScreen: React.FC<DashboardScreenProps> = ({
  dashboard,
  connections,
  signals,
  openTrades,
  closedTrades,
  apiCall,
  onRefresh,
  onNavigate,
  notify,
}) => {
  const { config, daily_protection: prot, mt5_bridge: mt5 } = dashboard;
  const maxTrades = config.trade_mode === 'SINGLE' ? 1 : config.max_open_trades;
  const pendingCount = signals.filter((s) => s.status === 'PENDING').length;
  const closedNetPnl = closedTrades.reduce((acc, t) => acc + Number(t.profit_usd || 0), 0);
  const priceFeedActive = connections?.mt5.price_feed_active ?? false;
  const freshSymbols = connections?.mt5.fresh_symbols_count ?? 0;

  const updateMode = async (mode: 'MANUAL' | 'AUTO_EXECUTION') => {
    try {
      await apiCall('PUT', '/api/config', { trading_mode: mode });
      await onRefresh();
      notify(mode === 'MANUAL' ? 'تم التحويل إلى الوضع اليدوي بأمان.' : 'تم تفعيل وضع التنفيذ الآلي.');
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  return (
    <div className="space-y-6">
      {prot.is_halted === 1 && (
        <div className="p-4 sm:p-5 bg-red-950/40 border border-red-800/80 rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1.5 min-w-0 flex-1">
            <div className="flex items-start gap-2 text-sm font-bold text-red-100 leading-snug">
              <ShieldAlert className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
              <span>تم إيقاف التداول إجبارياً بسبب حد الخسارة اليومية</span>
            </div>
            <p className="text-xs text-red-200/90 leading-relaxed break-words">{prot.halt_reason}</p>
          </div>
          <button
            type="button"
            onClick={async () => {
              try {
                await apiCall('POST', '/api/risk/reset-daily-loss', { confirm: true });
                await onRefresh();
                notify('تمت إعادة ضبط الحماية اليومية يدوياً.');
              } catch (e: any) {
                notify(e.message, true);
              }
            }}
            className="px-4 py-2.5 bg-red-600 hover:bg-red-500 text-white text-xs font-semibold rounded-lg cursor-pointer shrink-0 min-h-[40px]"
          >
            إعادة الضبط اليدوية
          </button>
        </div>
      )}

      {/* 7 Core Status KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between gap-3 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">حالة اتصال MT5</span>
            <PlugZap className={`w-4 h-4 shrink-0 ${mt5.connected ? 'text-emerald-400' : 'text-amber-400'}`} />
          </div>
          <div className={`text-lg font-bold leading-snug ${mt5.connected ? 'text-emerald-400' : 'text-amber-400'}`}>
            {mt5.connected ? 'متصل فعلياً' : 'غير متصل'}
          </div>
          <div className="text-xs text-slate-400 leading-relaxed break-words">
            {mt5.connected ? (
              <span className="font-mono-tabular">
                {mt5.account_login || '-'} · {mt5.server_name || '-'}
              </span>
            ) : (
              'بانتظار نبضة الخبير الآلي'
            )}
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between gap-3 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">حالة Gemini</span>
            <Bot className={`w-4 h-4 shrink-0 ${connections?.gemini.last_test?.ok ? 'text-emerald-400' : 'text-sky-400'}`} />
          </div>
          <div
            className={`text-lg font-bold leading-snug ${
              connections?.gemini.last_test?.ok
                ? 'text-emerald-400'
                : connections?.gemini.configured
                  ? 'text-amber-400'
                  : 'text-slate-200'
            }`}
          >
            {connections?.gemini.last_test?.ok
              ? 'متصل'
              : connections?.gemini.configured
                ? 'مهيأ (غير مختبر)'
                : 'غير مهيأ'}
          </div>
          <div className="text-xs text-slate-400 leading-relaxed break-words">
            <span className="font-mono-tabular">{connections?.gemini.model || 'gemini-4-hydrogen'}</span> · استشاري فقط
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between gap-3 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">حالة محرك التحليل</span>
            <Cpu className="w-4 h-4 text-emerald-400 shrink-0" />
          </div>
          <div className="text-lg font-bold text-slate-50 leading-snug">SMC نقي نشط</div>
          <div className="text-xs text-slate-400 leading-relaxed">
            الحد الأدنى: <span className="font-mono-tabular">{config.min_signal_score}/100</span> · معلقة:{' '}
            <span className="font-mono-tabular">{pendingCount}</span>
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between gap-3 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">حالة تغذية الأسعار</span>
            <Activity className={`w-4 h-4 shrink-0 ${priceFeedActive ? 'text-emerald-400' : 'text-slate-400'}`} />
          </div>
          <div className={`text-lg font-bold leading-snug ${priceFeedActive ? 'text-emerald-400' : 'text-slate-200'}`}>
            {priceFeedActive ? 'تغذية حية نشطة' : 'لا توجد أسعار حية'}
          </div>
          <div className="text-xs text-slate-400 leading-relaxed">
            {priceFeedActive ? (
              <>
                أزواج محدثة: <span className="font-mono-tabular">{freshSymbols}</span>
              </>
            ) : (
              <>
                الأزواج المراقبة: <span className="font-mono-tabular">{config.monitored_pairs.length}</span>
              </>
            )}
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between gap-3 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">عدد الصفقات المفتوحة</span>
            <TrendingUp className="w-4 h-4 text-slate-400 shrink-0" />
          </div>
          <div className="text-lg font-bold text-slate-50 leading-snug">
            <span className="font-mono-tabular">
              {openTrades.length} / {maxTrades}
            </span>
          </div>
          <div className="text-xs text-slate-400 leading-relaxed">
            {config.trade_mode === 'SINGLE' ? (
              'النظام: صفقة واحدة'
            ) : (
              <>
                النظام: متعدد (حد <span className="font-mono-tabular">{maxTrades}</span>)
              </>
            )}
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between gap-3 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">أرباح وخسائر الاختبار</span>
            <CandlestickChart className="w-4 h-4 text-slate-400 shrink-0" />
          </div>
          <div
            className={`text-lg font-bold leading-snug ${
              closedNetPnl >= 0 ? 'text-emerald-400' : 'text-red-400'
            }`}
          >
            <span className="font-mono-tabular">${closedNetPnl.toFixed(2)}</span>
          </div>
          <div className="text-xs text-slate-400 leading-relaxed">
            خسارة اليوم:{' '}
            <span className="font-mono-tabular">
              ${prot.total_daily_loss.toFixed(2)} / ${config.daily_loss_limit_usd.toFixed(2)}
            </span>
          </div>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between gap-3 min-w-0 sm:col-span-2 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">حالة وضع التداول الحالي</span>
            <span className="text-xs font-semibold text-amber-400">
              {config.paper_test_mode ? 'PAPER TEST (اختبار معزول)' : 'تداول حقيقي (LIVE)'}
            </span>
          </div>
          <div className="text-base sm:text-lg font-bold text-slate-50 leading-snug break-words">
            {TRADING_MODE_LABELS[config.trading_mode] || config.trading_mode}
          </div>
          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <button
              type="button"
              onClick={() => updateMode('MANUAL')}
              className={`px-3.5 py-2 text-xs font-semibold rounded-lg cursor-pointer min-h-[40px] ${
                config.trading_mode === 'MANUAL'
                  ? 'bg-emerald-600 text-slate-950'
                  : 'bg-slate-800 hover:bg-slate-700 text-slate-100'
              }`}
            >
              تفعيل الوضع اليدوي
            </button>
            <button
              type="button"
              onClick={() => updateMode('AUTO_EXECUTION')}
              disabled={prot.is_halted === 1}
              className={`px-3.5 py-2 text-xs font-semibold rounded-lg cursor-pointer disabled:opacity-40 min-h-[40px] ${
                config.trading_mode === 'AUTO_EXECUTION'
                  ? 'bg-emerald-600 text-slate-950'
                  : 'bg-slate-800 hover:bg-slate-700 text-slate-100'
              }`}
            >
              تشغيل التنفيذ الآلي
            </button>
          </div>
        </div>
      </div>

      {/* Concise Quick Actions / Workspace Navigation */}
      <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
        <div className="border-b border-slate-800 pb-3 space-y-1">
          <h2 className="text-base font-semibold text-slate-100 leading-snug">الانتقال السريع إلى مساحات العمل</h2>
          <p className="text-xs text-slate-400 leading-relaxed">
            يفتح كل قسم في صفحته المستقلة لضمان وضوح الإعدادات وعدم تكدّس البيانات.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <button
            type="button"
            onClick={() => onNavigate('connections_settings')}
            className="p-4 bg-slate-950 hover:bg-slate-800/80 border border-slate-800 rounded-xl text-right space-y-1.5 transition-colors cursor-pointer min-w-0"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100 leading-snug">
              <Link2 className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>إعدادات الربط</span>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              ربط MetaTrader 5 وGemini API ومفاتيح التكامل.
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('market_analysis')}
            className="p-4 bg-slate-950 hover:bg-slate-800/80 border border-slate-800 rounded-xl text-right space-y-1.5 transition-colors cursor-pointer min-w-0"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100 leading-snug">
              <CandlestickChart className="w-4 h-4 text-sky-400 shrink-0" />
              <span>تحليل السوق SMC</span>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              فحص السيولة، BOS، CHoCH، Order Blocks وFVG.
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('market_watch')}
            className="p-4 bg-slate-950 hover:bg-slate-800/80 border border-slate-800 rounded-xl text-right space-y-1.5 transition-colors cursor-pointer min-w-0"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100 leading-snug">
              <Activity className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>مراقبة الأسواق والأسعار</span>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              أسعار الأزواج الحية، السبريد، وإدارة الأزواج المراقبة.
            </p>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('trading_settings')}
            className="p-4 bg-slate-950 hover:bg-slate-800/80 border border-slate-800 rounded-xl text-right space-y-1.5 transition-colors cursor-pointer min-w-0"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-100 leading-snug">
              <TrendingUp className="w-4 h-4 text-amber-400 shrink-0" />
              <span>إعدادات التداول</span>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              الوضع اليدوي، الآلي، PAPER TEST، اللوت وSL/TP.
            </p>
          </button>
        </div>
      </section>
    </div>
  );
};
