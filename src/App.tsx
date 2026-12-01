import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Bell,
  Brain,
  CandlestickChart,
  Coins,
  Cpu,
  FileText,
  History,
  LayoutDashboard,
  Link2,
  Menu,
  PanelRightClose,
  PanelRightOpen,
  Radar,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { AuthGate } from './components/AuthGate';
import { ConnectionsSettingsScreen } from './components/ConnectionsSettingsScreen';
import { DashboardScreen } from './components/DashboardScreen';
import { MarketAndAiScreens } from './components/MarketAndAiScreens';
import { PageFooterNav, PageHeader, type NavEntry } from './components/PageHeader';
import { SystemAndLogsScreens } from './components/SystemAndLogsScreens';
import { TradingAndAccountScreens } from './components/TradingAndAccountScreens';
import type {
  ConnectionsStatusPayload,
  DashboardPayload,
  ScreenId,
  SignalRecord,
  TradeRecord,
} from './types';

interface SidebarNavItem extends NavEntry {
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_ITEMS: SidebarNavItem[] = [
  {
    id: 'dashboard',
    order: 1,
    label: '1. لوحة التحكم الرئيسية',
    shortLabel: 'لوحة التحكم الرئيسية',
    description: 'نظرة عامة فورية على اتصال MetaTrader 5 وGemini ومحرك التحليل وصفقات الاختبار.',
    path: '/',
    icon: LayoutDashboard,
  },
  {
    id: 'connections_settings',
    order: 2,
    label: '2. إعدادات الربط',
    shortLabel: 'إعدادات الربط',
    description: 'إدارة ربط MetaTrader 5 وGemini API ومفاتيح التكامل وفحص حالة الاتصالات الحية.',
    path: '/connections-settings',
    icon: Link2,
  },
  {
    id: 'ai_engine',
    order: 3,
    label: '3. محرك الذكاء الاصطناعي',
    shortLabel: 'محرك الذكاء الاصطناعي',
    description: 'حالة خدمة Gemini الاستشارية وضبط معيار التقييم الهيكلي لإشارات SMC.',
    path: '/ai-engine',
    icon: Cpu,
  },
  {
    id: 'market_analysis',
    order: 4,
    label: '4. تحليل السوق SMC',
    shortLabel: 'تحليل السوق SMC',
    description: 'تحليل Liquidity وBOS وCHoCH وOrder Blocks وFair Value Gaps وPremium & Discount.',
    path: '/market-analysis',
    icon: CandlestickChart,
  },
  {
    id: 'market_watch',
    order: 5,
    label: '5. مراقبة الأسواق والأسعار',
    shortLabel: 'مراقبة الأسواق والأسعار',
    description: 'متابعة أسعار الأزواج الحية من MetaTrader 5، السبريد، وإدارة قائمة الأزواج المراقبة.',
    path: '/market-watch',
    icon: Radar,
  },
  {
    id: 'open_positions',
    order: 6,
    label: '6. الصفقات المفتوحة',
    shortLabel: 'الصفقات المفتوحة',
    description: 'متابعة الصفقات المفتوحة حالياً وحماية الصفقات اليدوية وإغلاق صفقات الاختبار.',
    path: '/open-positions',
    icon: Activity,
  },
  {
    id: 'trade_history',
    order: 7,
    label: '7. سجل الصفقات',
    shortLabel: 'سجل الصفقات',
    description: 'سجل الصفقات المغلقة مع صافي الربح والخسارة والعمولات والمبادلات والسبب الهيكلي.',
    path: '/trade-history',
    icon: History,
  },
  {
    id: 'money_management',
    order: 8,
    label: '8. إدارة رأس المال',
    shortLabel: 'إدارة رأس المال',
    description: 'تحديد مبلغ المخاطرة بالدولار لكل صفقة وضوابط نظام المضاعفات المقيد.',
    path: '/money-management',
    icon: Coins,
  },
  {
    id: 'risk_management',
    order: 9,
    label: '9. إدارة المخاطر',
    shortLabel: 'إدارة المخاطر',
    description: 'التحكم بعدد الصفقات المفتوحة وحد التعرض الإجمالي ونظام الحماية اليومية من الخسارة.',
    path: '/risk-management',
    icon: ShieldAlert,
  },
  {
    id: 'trading_settings',
    order: 10,
    label: '10. إعدادات التداول',
    shortLabel: 'إعدادات التداول',
    description: 'الوضع اليدوي، الوضع الآلي، عزل PAPER TEST، إعدادات اللوت، وقواعد SL وTP.',
    path: '/trading-settings',
    icon: SlidersHorizontal,
  },
  {
    id: 'ai_learning',
    order: 11,
    label: '11. التعلم الذكي وتقييم الأداء',
    shortLabel: 'التعلم الذكي والأداء',
    description: 'تحليل إحصائي للقراءة فقط لمعدل النجاح ومعامل الربح وفق عتبة 30 صفقة.',
    path: '/ai-learning',
    icon: Brain,
  },
  {
    id: 'notifications_settings',
    order: 12,
    label: '12. التنبيهات والإشعارات',
    shortLabel: 'التنبيهات والإشعارات',
    description: 'إدارة إشعارات WhatsApp Business Cloud API واختبار إرسال التنبيهات.',
    path: '/notifications',
    icon: Bell,
  },
  {
    id: 'audit_logs',
    order: 13,
    label: '13. سجل الأحداث والأخطاء',
    shortLabel: 'سجل الأحداث والأخطاء',
    description: 'عرض سجلات النظام والتدقيق الأمني وتصفية التنبيهات الحرجة والتحذيرات.',
    path: '/audit-logs',
    icon: FileText,
  },
  {
    id: 'general_settings',
    order: 14,
    label: '14. الإعدادات العامة',
    shortLabel: 'الإعدادات العامة',
    description: 'النسخ الاحتياطي لقاعدة البيانات وضوابط الأمان العامة وتسجيل الخروج الآمن.',
    path: '/settings',
    icon: Settings,
  },
];

const PATH_TO_SCREEN = new Map<string, ScreenId>(
  NAV_ITEMS.map((item) => [item.path, item.id])
);
PATH_TO_SCREEN.set('/connections', 'connections_settings');
PATH_TO_SCREEN.set('/mt5-connection', 'connections_settings');
PATH_TO_SCREEN.set('/manual-trading', 'trading_settings');
PATH_TO_SCREEN.set('/automatic-trading', 'trading_settings');
PATH_TO_SCREEN.set('/signal-approval', 'market_analysis');
PATH_TO_SCREEN.set('/multipliers-settings', 'money_management');
PATH_TO_SCREEN.set('/daily-loss-protection', 'risk_management');
PATH_TO_SCREEN.set('/whatsapp-settings', 'notifications_settings');
PATH_TO_SCREEN.set('/reports', 'ai_learning');
PATH_TO_SCREEN.set('/security-settings', 'general_settings');

function screenFromLocation(): ScreenId {
  if (typeof window === 'undefined') return 'dashboard';
  const cleaned = window.location.pathname.replace(/\/+$/, '') || '/';
  return PATH_TO_SCREEN.get(cleaned) || 'dashboard';
}

export default function App() {
  const [token, setToken] = useState<string | null>(null);
  const [username, setUsername] = useState<string>('');
  const [needsSetup, setNeedsSetup] = useState<boolean>(false);
  const [checkingAuth, setCheckingAuth] = useState<boolean>(true);
  const [activeScreen, setActiveScreen] = useState<ScreenId>(() => screenFromLocation());
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false);
  const [desktopSidebarOpen, setDesktopSidebarOpen] = useState<boolean>(true);

  const [dashboard, setDashboard] = useState<DashboardPayload | null>(null);
  const [connections, setConnections] = useState<ConnectionsStatusPayload | null>(null);
  const [signals, setSignals] = useState<SignalRecord[]>([]);
  const [openTrades, setOpenTrades] = useState<TradeRecord[]>([]);
  const [closedTrades, setClosedTrades] = useState<TradeRecord[]>([]);
  const [toast, setToast] = useState<{ text: string; isError: boolean } | null>(null);

  const notify = useCallback((text: string, isError = false) => {
    setToast({ text, isError });
    window.setTimeout(() => {
      setToast((prev) => (prev?.text === text ? null : prev));
    }, 5000);
  }, []);

  const navigateTo = useCallback((screenId: ScreenId) => {
    setActiveScreen(screenId);
    setMobileMenuOpen(false);
    const targetPath = NAV_ITEMS.find((n) => n.id === screenId)?.path || '/';
    if (window.location.pathname !== targetPath) {
      window.history.pushState({ screenId }, '', targetPath);
    }
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, []);

  useEffect(() => {
    const onPopState = () => setActiveScreen(screenFromLocation());
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  useEffect(() => {
    if (!mobileMenuOpen) {
      document.body.style.overflow = '';
      return;
    }
    document.body.style.overflow = 'hidden';
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileMenuOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = '';
      window.removeEventListener('keydown', onKey);
    };
  }, [mobileMenuOpen]);

  const apiCall = useCallback(
    async <T = unknown,>(method: string, path: string, body?: unknown): Promise<T> => {
      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      if (token) headers.Authorization = `Bearer ${token}`;
      const res = await fetch(path, {
        method,
        headers,
        body: body !== undefined && method !== 'GET' ? JSON.stringify(body) : undefined,
      });
      const data = await res.json();
      if (res.status === 401) {
        setToken(null);
      }
      if (!res.ok || data.ok === false) {
        throw new Error(data.error || `HTTP ${res.status}`);
      }
      return data as T;
    },
    [token]
  );

  const refreshData = useCallback(async () => {
    if (!token) return;
    try {
      const [dashRes, sigRes, openRes, histRes, connRes] = await Promise.all([
        apiCall<DashboardPayload & { ok: boolean }>('GET', '/api/dashboard'),
        apiCall<{ signals: SignalRecord[] }>('GET', '/api/signals'),
        apiCall<{ trades: TradeRecord[] }>('GET', '/api/trades/open'),
        apiCall<{ trades: TradeRecord[] }>('GET', '/api/trades/history'),
        apiCall<ConnectionsStatusPayload>('GET', '/api/connections/status'),
      ]);
      setDashboard(dashRes);
      setSignals(sigRes.signals);
      setOpenTrades(openRes.trades);
      setClosedTrades(histRes.trades);
      setConnections(connRes);
    } catch (e: any) {
      notify(e.message, true);
    }
  }, [token, apiCall, notify]);

  useEffect(() => {
    fetch('/api/auth/status')
      .then((r) => r.json())
      .then((d) => {
        setNeedsSetup(Boolean(d.needs_setup));
      })
      .catch(() => {})
      .finally(() => setCheckingAuth(false));
  }, []);

  useEffect(() => {
    if (token) {
      refreshData();
    }
  }, [token, refreshData]);

  if (checkingAuth) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-300 flex items-center justify-center p-6 text-sm" dir="rtl">
        جارٍ التحقق من حالة الخادم...
      </div>
    );
  }

  if (!token) {
    return (
      <AuthGate
        needsSetup={needsSetup}
        onAuthenticated={(tok, user) => {
          setToken(tok);
          setUsername(user);
          setNeedsSetup(false);
        }}
      />
    );
  }

  const activeIndex = NAV_ITEMS.findIndex((n) => n.id === activeScreen);
  const activeNav = NAV_ITEMS[activeIndex] || NAV_ITEMS[0];
  const prevNav = activeIndex > 0 ? NAV_ITEMS[activeIndex - 1] : undefined;
  const nextNav = activeIndex >= 0 && activeIndex < NAV_ITEMS.length - 1 ? NAV_ITEMS[activeIndex + 1] : undefined;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex" dir="rtl">
      {/* Backdrop for mobile drawer */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/70 lg:hidden"
          onClick={() => setMobileMenuOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar: completely unrendered/hidden (`display: none`) on mobile when closed so it can NEVER overlap page content */}
      <aside
        aria-label="القائمة الرئيسية"
        className={`${
          mobileMenuOpen
            ? 'fixed inset-y-0 right-0 z-50 flex w-72 max-w-[85vw] h-dvh shadow-2xl'
            : 'hidden'
        } ${
          desktopSidebarOpen
            ? 'lg:sticky lg:top-0 lg:z-20 lg:flex lg:w-72 lg:h-screen lg:shrink-0'
            : 'lg:hidden'
        } bg-slate-900 border-l border-slate-800 flex-col`}
      >
        <div className="px-4 py-4 border-b border-slate-800 flex items-center justify-between gap-2 shrink-0">
          <div className="min-w-0 flex-1">
            <div className="text-base font-bold text-slate-50 leading-snug" dir="ltr">
              SMC BRAIN AI
            </div>
            <div className="text-xs text-slate-400 mt-0.5 leading-snug">
              {dashboard?.config.paper_test_mode ? 'بيئة PAPER TEST المعزولة' : 'بيئة التداول الحقيقي'}
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            className="p-2 text-slate-400 hover:text-slate-100 rounded-lg lg:hidden cursor-pointer shrink-0 min-h-[40px] min-w-[40px] flex items-center justify-center"
            aria-label="إغلاق القائمة"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto overscroll-contain p-2.5 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const selected = activeScreen === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => navigateTo(item.id)}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 text-xs rounded-lg transition-colors cursor-pointer text-right min-h-[42px] ${
                  selected
                    ? 'bg-emerald-500/15 text-emerald-300 font-semibold border border-emerald-500/30'
                    : 'text-slate-300 hover:bg-slate-800/80 hover:text-slate-50 border border-transparent'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="leading-snug break-words flex-1">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="px-4 py-3 border-t border-slate-800 text-xs text-slate-400 flex items-center justify-between gap-2 shrink-0">
          <span className="truncate min-w-0">الحساب: {username || 'admin'}</span>
          <span className="font-mono-tabular shrink-0">
            {activeNav.order} / {NAV_ITEMS.length}
          </span>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Clean Auto-Height Sticky Top Header */}
        <header className="min-h-[56px] py-2 px-4 sm:px-6 border-b border-slate-800 bg-slate-950/95 backdrop-blur flex flex-wrap items-center justify-between gap-3 sticky top-0 z-30">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="p-2 bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-lg text-slate-200 lg:hidden cursor-pointer shrink-0 min-h-[40px] min-w-[40px] flex items-center justify-center"
              aria-label="فتح القائمة"
            >
              <Menu className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={() => setDesktopSidebarOpen((v) => !v)}
              className="hidden lg:inline-flex items-center justify-center p-2 bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-lg text-slate-200 cursor-pointer shrink-0 min-h-[40px] min-w-[40px]"
              aria-label={desktopSidebarOpen ? 'إخفاء القائمة الجانبية' : 'إظهار القائمة الجانبية'}
            >
              {desktopSidebarOpen ? (
                <PanelRightClose className="w-4 h-4" />
              ) : (
                <PanelRightOpen className="w-4 h-4" />
              )}
            </button>

            <span className="text-sm font-bold text-slate-50 shrink-0" dir="ltr">
              SMC BRAIN AI
            </span>
          </div>

          <div className="hidden md:block text-xs font-medium text-slate-400 truncate max-w-xs min-w-0">
            {activeNav.shortLabel}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={refreshData}
              className="px-3.5 py-2 bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-100 text-xs font-medium rounded-lg cursor-pointer min-h-[40px]"
            >
              تحديث البيانات
            </button>
          </div>
        </header>

        <main className="flex-1 w-full max-w-7xl mx-auto p-4 sm:p-6 lg:p-8 min-w-0">
          {toast && (
            <div
              role="status"
              className={`mb-5 px-4 py-3 rounded-xl border text-xs leading-relaxed break-words ${
                toast.isError
                  ? 'bg-red-950/60 border-red-800 text-red-200'
                  : 'bg-emerald-950/60 border-emerald-800 text-emerald-200'
              }`}
            >
              {toast.text}
            </div>
          )}

          <PageHeader
            title={activeNav.label}
            description={activeNav.description}
            showBack={activeScreen !== 'dashboard'}
            onBack={() => navigateTo('dashboard')}
            onRefresh={refreshData}
          />

          {!dashboard ? (
            <div className="p-6 bg-slate-900 border border-slate-800 rounded-xl text-sm text-slate-400">
              جارٍ تحميل البيانات الحقيقية من الخادم...
            </div>
          ) : activeScreen === 'dashboard' ? (
            <DashboardScreen
              dashboard={dashboard}
              connections={connections}
              signals={signals}
              openTrades={openTrades}
              closedTrades={closedTrades}
              apiCall={apiCall}
              onRefresh={refreshData}
              onNavigate={navigateTo}
              notify={notify}
            />
          ) : activeScreen === 'connections_settings' ? (
            <ConnectionsSettingsScreen
              apiCall={apiCall}
              onRefreshDashboard={refreshData}
              notify={notify}
              connections={connections}
              onConnectionsLoaded={setConnections}
            />
          ) : activeScreen === 'ai_engine' ||
            activeScreen === 'market_analysis' ||
            activeScreen === 'market_watch' ? (
            <MarketAndAiScreens
              screen={activeScreen}
              dashboard={dashboard}
              connections={connections}
              signals={signals}
              apiCall={apiCall}
              onRefresh={refreshData}
              onConnectionsLoaded={setConnections}
              notify={notify}
            />
          ) : activeScreen === 'open_positions' ||
            activeScreen === 'trade_history' ||
            activeScreen === 'money_management' ||
            activeScreen === 'risk_management' ||
            activeScreen === 'trading_settings' ? (
            <TradingAndAccountScreens
              screen={activeScreen}
              dashboard={dashboard}
              signals={signals}
              openTrades={openTrades}
              closedTrades={closedTrades}
              apiCall={apiCall}
              onRefresh={refreshData}
              notify={notify}
            />
          ) : (
            <SystemAndLogsScreens
              screen={activeScreen}
              dashboard={dashboard}
              apiCall={apiCall}
              onRefresh={refreshData}
              onLogout={async () => {
                await apiCall('POST', '/api/auth/logout', {}).catch(() => {});
                setToken(null);
              }}
              notify={notify}
            />
          )}

          <PageFooterNav prev={prevNav} next={nextNav} onNavigate={navigateTo} />
        </main>
      </div>
    </div>
  );
}
