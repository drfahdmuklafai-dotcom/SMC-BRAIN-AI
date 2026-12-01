import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Eye,
  EyeOff,
  KeyRound,
  PlugZap,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import type { ConnectionsStatusPayload, VaultSecretStatus } from '../types';

interface Props {
  apiCall: <T = unknown>(method: string, path: string, body?: unknown) => Promise<T>;
  onRefreshDashboard: () => Promise<void>;
  notify: (msg: string, isError?: boolean) => void;
  connections: ConnectionsStatusPayload | null;
  onConnectionsLoaded: (data: ConnectionsStatusPayload) => void;
}

type ConnectionSubTab = 'all' | 'mt5' | 'gemini' | 'api_keys' | 'status';

const SecretStatusLine: React.FC<{
  status: VaultSecretStatus;
  secretKey: string;
  onDelete: (key: string) => Promise<void>;
}> = ({ status, secretKey, onDelete }) => {
  if (!status.configured) {
    return <p className="text-xs text-slate-400">الحالة: غير مضبوط على الخادم</p>;
  }
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-emerald-400">
      <span className="break-words min-w-0 flex-1">
        محفوظ ومخفي (<span className="font-mono-tabular">{status.masked}</span>) ·{' '}
        {status.source === 'vault' ? 'خزنة الخادم المشفرة' : 'متغير البيئة'}
      </span>
      {status.source === 'vault' && (
        <button
          type="button"
          onClick={() => onDelete(secretKey)}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 text-red-400 hover:text-red-300 bg-red-950/30 border border-red-900/50 rounded-md cursor-pointer shrink-0 min-h-[32px]"
        >
          <Trash2 className="w-3.5 h-3.5 shrink-0" />
          <span>حذف</span>
        </button>
      )}
    </div>
  );
};

interface SecretInputProps {
  label: string;
  description: string;
  value: string;
  onChange: (val: string) => void;
  placeholder: string;
  secretKey: string;
  status?: VaultSecretStatus;
  onDelete: (key: string) => Promise<void>;
  allowToggle?: boolean;
  isTextField?: boolean;
}

const SecretInputField: React.FC<SecretInputProps> = ({
  label,
  description,
  value,
  onChange,
  placeholder,
  secretKey,
  status,
  onDelete,
  allowToggle = true,
  isTextField = false,
}) => {
  const [visible, setVisible] = useState(false);

  return (
    <div className="space-y-2 min-w-0">
      <div className="space-y-0.5">
        <label className="block text-xs font-semibold text-slate-200 break-words" dir="ltr">
          {label}
        </label>
        <p className="text-xs text-slate-400 leading-relaxed break-words">{description}</p>
      </div>
      <div className="flex items-center bg-slate-950 border border-slate-800 rounded-lg overflow-hidden focus-within:border-emerald-500 min-w-0">
        <input
          type={isTextField || visible ? 'text' : 'password'}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          autoComplete="new-password"
          dir="ltr"
          className="flex-1 min-w-0 w-full bg-transparent px-3 py-2.5 text-xs font-mono-tabular text-slate-100 placeholder:text-slate-500 focus:outline-none min-h-[44px]"
        />
        {allowToggle && !isTextField && (
          <button
            type="button"
            onClick={() => setVisible((v) => !v)}
            className="px-3 min-h-[44px] flex items-center justify-center text-slate-400 hover:text-slate-100 border-s border-slate-800 cursor-pointer shrink-0"
            aria-label={`إظهار أو إخفاء ${label}`}
          >
            {visible ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
          </button>
        )}
      </div>
      {status && <SecretStatusLine status={status} secretKey={secretKey} onDelete={onDelete} />}
    </div>
  );
};

export const ConnectionsSettingsScreen: React.FC<Props> = ({
  apiCall,
  onRefreshDashboard,
  notify,
  connections,
  onConnectionsLoaded,
}) => {
  const [subTab, setSubTab] = useState<ConnectionSubTab>('all');
  const [loading, setLoading] = useState(!connections);

  // MT5 state
  const [mt5Secret, setMt5Secret] = useState('');
  const [backendUrl, setBackendUrl] = useState(connections?.mt5.backend_url || '');
  const [mt5TestMsg, setMt5TestMsg] = useState<{ ok: boolean; text: string } | null>(null);

  // Gemini state
  const [geminiKey, setGeminiKey] = useState('');
  const [geminiTestMsg, setGeminiTestMsg] = useState<{ ok: boolean; text: string } | null>(null);

  // WhatsApp / API Keys state
  const [waToken, setWaToken] = useState('');
  const [waPhoneId, setWaPhoneId] = useState('');
  const [waVerifyToken, setWaVerifyToken] = useState('');
  const [waAppSecret, setWaAppSecret] = useState('');
  const [waAllowedNumbers, setWaAllowedNumbers] = useState('');
  const [waTestMsg, setWaTestMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiCall<ConnectionsStatusPayload>('GET', '/api/connections/status');
      onConnectionsLoaded(data);
      setBackendUrl((prev) => prev || data.mt5.backend_url || window.location.origin);
    } catch (e: any) {
      notify(e.message, true);
    } finally {
      setLoading(false);
    }
  }, [apiCall, notify, onConnectionsLoaded]);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const deleteSecret = async (secretName: string) => {
    try {
      const res = await apiCall<{ connections: ConnectionsStatusPayload }>(
        'DELETE',
        `/api/connections/secret/${secretName}`
      );
      onConnectionsLoaded(res.connections);
      await onRefreshDashboard();
      notify(`تم حذف المفتاح ${secretName} من الخزنة المشفرة.`);
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  const saveMt5 = async () => {
    try {
      const res = await apiCall<{ connections: ConnectionsStatusPayload }>('PUT', '/api/connections/mt5', {
        backend_url: backendUrl,
        mt5_bridge_secret: mt5Secret,
      });
      onConnectionsLoaded(res.connections);
      setMt5Secret('');
      await onRefreshDashboard();
      notify('تم حفظ إعدادات ربط MetaTrader 5 في الخادم بأمان.');
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  const testMt5 = async () => {
    try {
      const res = await apiCall<{ ok: boolean; message: string; mt5: ConnectionsStatusPayload['mt5'] }>(
        'POST',
        '/api/connections/mt5/test',
        {}
      );
      setMt5TestMsg({ ok: res.ok, text: res.message });
      if (connections) {
        onConnectionsLoaded({ ...connections, mt5: res.mt5 });
      }
      notify(res.message, !res.ok);
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  const saveGemini = async () => {
    try {
      const res = await apiCall<{ connections: ConnectionsStatusPayload }>('PUT', '/api/connections/gemini', {
        gemini_api_key: geminiKey,
      });
      onConnectionsLoaded(res.connections);
      setGeminiKey('');
      notify('تم حفظ مفتاح GEMINI_API_KEY مشفراً في الخادم وإخفاؤه.');
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  const testGemini = async () => {
    try {
      const res = await apiCall<{
        ok: boolean;
        message: string;
        connections: ConnectionsStatusPayload;
      }>('POST', '/api/connections/gemini/test', {});
      onConnectionsLoaded(res.connections);
      setGeminiTestMsg({ ok: res.ok, text: res.message });
      notify(res.message, !res.ok);
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  const saveWhatsApp = async (alsoTest: boolean) => {
    try {
      const hasInput = Boolean(
        waToken.trim() ||
          waPhoneId.trim() ||
          waVerifyToken.trim() ||
          waAppSecret.trim() ||
          waAllowedNumbers.trim()
      );
      if (hasInput) {
        const res = await apiCall<{ connections: ConnectionsStatusPayload }>('PUT', '/api/connections/whatsapp', {
          whatsapp_access_token: waToken,
          whatsapp_phone_number_id: waPhoneId,
          whatsapp_verify_token: waVerifyToken,
          whatsapp_app_secret: waAppSecret,
          whatsapp_allowed_numbers: waAllowedNumbers,
        });
        onConnectionsLoaded(res.connections);
        setWaToken('');
        setWaPhoneId('');
        setWaVerifyToken('');
        setWaAppSecret('');
        setWaAllowedNumbers('');
        await onRefreshDashboard();
        if (!alsoTest) notify('تم حفظ مفاتيح WhatsApp Business في الخزنة المشفرة.');
      }
      if (alsoTest) {
        const testRes = await apiCall<{
          ok: boolean;
          message: string;
          connections: ConnectionsStatusPayload;
        }>('POST', '/api/connections/whatsapp/test', {});
        onConnectionsLoaded(testRes.connections);
        setWaTestMsg({ ok: testRes.ok, text: testRes.message });
        notify(testRes.message, !testRes.ok);
      } else if (!hasInput) {
        notify('أدخل قيمة واحدة على الأقل قبل الحفظ.', true);
      }
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  const conn = connections;
  const subTabs: Array<{ id: ConnectionSubTab; label: string }> = [
    { id: 'all', label: 'جميع الأقسام' },
    { id: 'status', label: 'حالة الاتصالات' },
    { id: 'mt5', label: 'ربط MetaTrader 5' },
    { id: 'gemini', label: 'إعدادات Gemini API' },
    { id: 'api_keys', label: 'إعدادات مفاتيح API' },
  ];

  if (loading && !conn) {
    return <div className="text-sm text-slate-400">جارٍ قراءة حالة الاتصالات الحقيقية من الخادم...</div>;
  }

  return (
    <div className="space-y-6">
      {/* Sub-navigation bar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="grid grid-cols-2 sm:flex sm:flex-wrap gap-1.5 p-1.5 bg-slate-900 border border-slate-800 rounded-xl w-full lg:w-auto">
          {subTabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id)}
              className={`px-3 py-2 text-xs font-medium rounded-lg transition-colors cursor-pointer text-center min-h-[38px] ${
                subTab === t.id
                  ? 'bg-emerald-600 text-slate-950 font-semibold'
                  : 'text-slate-300 bg-slate-950/60 sm:bg-transparent hover:bg-slate-800 hover:text-slate-100'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={loadStatus}
          className="inline-flex items-center justify-center gap-2 px-4 py-2 bg-slate-900 hover:bg-slate-800 border border-slate-800 text-xs text-slate-100 rounded-lg cursor-pointer shrink-0 min-h-[40px] self-start lg:self-auto"
        >
          <RefreshCw className="w-3.5 h-3.5 shrink-0" />
          <span>تحديث حالة الاتصالات</span>
        </button>
      </div>

      {/* Section: Live Connections Status */}
      {(subTab === 'all' || subTab === 'status') && (
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="flex items-start gap-2.5 border-b border-slate-800 pb-3 min-w-0">
            <Activity className="w-4 h-4 text-emerald-400 shrink-0 mt-1" />
            <div className="min-w-0 flex-1 space-y-0.5">
              <h2 className="text-base font-semibold text-slate-100 leading-snug">حالة الاتصالات الحقيقية</h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                تُعرض الحالة بناءً على آخر فحص فعلي ونبضة خبير MT5 دون أي بيانات مصطنعة.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1.5 min-w-0">
              <div className="text-xs text-slate-400">اتصال MetaTrader 5</div>
              <div className={`text-sm font-bold leading-snug ${conn?.mt5.connected ? 'text-emerald-400' : 'text-amber-400'}`}>
                {conn?.mt5.connected ? (
                  <>
                    متصل (<span className="font-mono-tabular">{conn.mt5.account_login || 'MT5'}</span>)
                  </>
                ) : (
                  'غير متصل'
                )}
              </div>
              <div className="text-xs text-slate-400 leading-relaxed break-words">
                آخر نبضة:{' '}
                {conn?.mt5.last_heartbeat_at ? (
                  <span className="font-mono-tabular">{conn.mt5.last_heartbeat_at}</span>
                ) : (
                  'لا توجد نبضة بعد'
                )}
              </div>
            </div>

            <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1.5 min-w-0">
              <div className="text-xs text-slate-400">تغذية الأسعار الحية</div>
              <div className={`text-sm font-bold leading-snug ${conn?.mt5.price_feed_active ? 'text-emerald-400' : 'text-slate-200'}`}>
                {conn?.mt5.price_feed_active
                  ? `نشطة (${conn.mt5.fresh_symbols_count} أزواج)`
                  : 'غير نشطة حالياً'}
              </div>
              <div className="text-xs text-slate-400 leading-relaxed break-words">
                آخر تحديث:{' '}
                {conn?.mt5.latest_price_at ? (
                  <span className="font-mono-tabular">{conn.mt5.latest_price_at}</span>
                ) : (
                  'غير متاح'
                )}
              </div>
            </div>

            <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1.5 min-w-0">
              <div className="text-xs text-slate-400">خدمة Gemini API</div>
              <div
                className={`text-sm font-bold leading-snug break-words ${
                  conn?.gemini.last_test?.ok
                    ? 'text-emerald-400'
                    : conn?.gemini.configured
                      ? 'text-amber-400'
                      : 'text-slate-200'
                }`}
              >
                {conn?.gemini.last_test?.ok
                  ? `متصل (${conn.gemini.model})`
                  : conn?.gemini.configured
                    ? 'مضبوط — بانتظار الاختبار'
                    : 'غير مضبوط'}
              </div>
              <div className="text-xs text-slate-400 leading-relaxed break-words">
                النموذج: <span className="font-mono-tabular">{conn?.gemini.model || 'gemini-4-hydrogen'}</span>
              </div>
            </div>

            <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1.5 min-w-0">
              <div className="text-xs text-slate-400">WhatsApp Business Cloud</div>
              <div
                className={`text-sm font-bold leading-snug ${
                  conn?.whatsapp.last_test?.ok
                    ? 'text-emerald-400'
                    : conn?.whatsapp.configured
                      ? 'text-amber-400'
                      : 'text-slate-200'
                }`}
              >
                {conn?.whatsapp.last_test?.ok
                  ? 'متصل بـ Meta Cloud API'
                  : conn?.whatsapp.configured
                    ? 'مفاتيح محفوظة'
                    : 'غير مضبوط (اختياري)'}
              </div>
              <div className="text-xs text-slate-400 leading-relaxed">
                الإشعارات والأوامر عبر Meta Webhook
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Section: MetaTrader 5 Connection */}
      {(subTab === 'all' || subTab === 'mt5') && (
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 pb-3">
            <div className="flex items-start gap-2.5 min-w-0 flex-1">
              <PlugZap className="w-4 h-4 text-emerald-400 shrink-0 mt-1" />
              <div className="min-w-0 flex-1 space-y-0.5">
                <h2 className="text-base font-semibold text-slate-100 leading-snug">ربط MetaTrader 5</h2>
                <p className="text-xs text-slate-400 leading-relaxed">
                  توصيل الخبير الآلي SMC_Brain_AI.mq5 بالخادم عبر مفتاح جسر مشفر ومصادق عليه.
                </p>
              </div>
            </div>
            <span className={`text-xs font-semibold shrink-0 ${conn?.mt5.connected ? 'text-emerald-400' : 'text-amber-400'}`}>
              {conn?.mt5.connected ? 'متصل فعلياً' : 'غير متصل'}
            </span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {conn && (
              <SecretInputField
                label="MT5_BRIDGE_SECRET"
                description="مفتاح مشترك بطول 16 حرفاً على الأقل يطابق قيمة InpBridgeSecret داخل خبير MT5."
                value={mt5Secret}
                onChange={setMt5Secret}
                placeholder="Min 16 characters secret..."
                secretKey="MT5_BRIDGE_SECRET"
                status={conn.mt5.secret_status}
                onDelete={deleteSecret}
              />
            )}

            <div className="space-y-2 min-w-0">
              <div className="space-y-0.5">
                <label className="block text-xs font-semibold text-slate-200">عنوان خادم Backend</label>
                <p className="text-xs text-slate-400 leading-relaxed">
                  الرابط الذي يتصل به الخبير الآلي داخل MetaTrader 5 (قيمة InpBackendUrl).
                </p>
              </div>
              <input
                type="url"
                value={backendUrl}
                onChange={(e) => setBackendUrl(e.target.value)}
                placeholder="https://server.example.com"
                dir="ltr"
                className="w-full min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-emerald-500 min-h-[44px]"
              />
            </div>
          </div>

          {mt5TestMsg && (
            <div
              className={`p-3.5 rounded-lg border text-xs leading-relaxed break-words ${
                mt5TestMsg.ok
                  ? 'bg-emerald-950/40 border-emerald-800 text-emerald-200'
                  : 'bg-amber-950/40 border-amber-800 text-amber-200'
              }`}
            >
              {mt5TestMsg.text}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={saveMt5}
              className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[40px]"
            >
              حفظ الإعدادات
            </button>
            <button
              type="button"
              onClick={testMt5}
              className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium rounded-lg cursor-pointer min-h-[40px]"
            >
              اختبار الاتصال
            </button>
          </div>
        </section>
      )}

      {/* Section: Gemini API */}
      {(subTab === 'all' || subTab === 'gemini') && (
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 pb-3">
            <div className="flex items-start gap-2.5 min-w-0 flex-1">
              <KeyRound className="w-4 h-4 text-sky-400 shrink-0 mt-1" />
              <div className="min-w-0 flex-1 space-y-0.5">
                <h2 className="text-base font-semibold text-slate-100 leading-snug">إعدادات Gemini API</h2>
                <p className="text-xs text-slate-400 leading-relaxed">
                  تفسير بيانات تحليل SMC باللغة العربية فقط دون أي صلاحية لتعديل اللوت أو المخاطرة أو الحماية اليومية.
                </p>
              </div>
            </div>
            <span
              className={`text-xs font-semibold shrink-0 ${
                conn?.gemini.last_test?.ok
                  ? 'text-emerald-400'
                  : conn?.gemini.configured
                    ? 'text-amber-400'
                    : 'text-slate-400'
              }`}
            >
              {conn?.gemini.last_test?.ok
                ? `متصل (${conn.gemini.model})`
                : conn?.gemini.configured
                  ? 'مهيأ — اضغط اختبار'
                  : 'غير مهيأ'}
            </span>
          </div>

          <div className="max-w-xl">
            {conn && (
              <SecretInputField
                label="GEMINI_API_KEY"
                description="يُحفظ مشفراً على الخادم فقط ويُستدعى عبر نقطة Backend الخلفية لنموذج gemini-4-hydrogen."
                value={geminiKey}
                onChange={setGeminiKey}
                placeholder="AIza..."
                secretKey="GEMINI_API_KEY"
                status={conn.gemini.secret_status}
                onDelete={deleteSecret}
              />
            )}
          </div>

          {(geminiTestMsg || conn?.gemini.last_test) && (
            <div
              className={`p-3.5 rounded-lg border text-xs leading-relaxed break-words ${
                (geminiTestMsg?.ok ?? conn?.gemini.last_test?.ok)
                  ? 'bg-emerald-950/40 border-emerald-800 text-emerald-200'
                  : 'bg-amber-950/40 border-amber-800 text-amber-200'
              }`}
            >
              {geminiTestMsg?.text || conn?.gemini.last_test?.message}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={saveGemini}
              className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[40px]"
            >
              حفظ المفتاح
            </button>
            <button
              type="button"
              onClick={testGemini}
              className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium rounded-lg cursor-pointer min-h-[40px]"
            >
              اختبار الاتصال بخدمة Gemini
            </button>
          </div>
        </section>
      )}

      {/* Section: API Keys (WhatsApp Business & Vault Security) */}
      {(subTab === 'all' || subTab === 'api_keys') && (
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 pb-3">
            <div className="flex items-start gap-2.5 min-w-0 flex-1">
              <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-1" />
              <div className="min-w-0 flex-1 space-y-0.5">
                <h2 className="text-base font-semibold text-slate-100 leading-snug">
                  إعدادات مفاتيح API (WhatsApp Business والأمان)
                </h2>
                <p className="text-xs text-slate-400 leading-relaxed">
                  إدارة مفاتيح Meta Cloud API الاختيارية؛ تُخفى جميع القيم بعد الحفظ وتُدار من الخادم فقط.
                </p>
              </div>
            </div>
            <span
              className={`text-xs font-semibold shrink-0 ${
                conn?.whatsapp.last_test?.ok
                  ? 'text-emerald-400'
                  : conn?.whatsapp.configured
                    ? 'text-amber-400'
                    : 'text-slate-400'
              }`}
            >
              {conn?.whatsapp.last_test?.ok
                ? 'متصل بـ Meta Cloud API'
                : conn?.whatsapp.configured
                  ? 'مفاتيح محفوظة'
                  : 'غير مهيأ (اختياري)'}
            </span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {conn && (
              <>
                <SecretInputField
                  label="WHATSAPP_ACCESS_TOKEN"
                  description="رمز الوصول الدائم لتطبيق Meta WhatsApp Business."
                  value={waToken}
                  onChange={setWaToken}
                  placeholder="EAAG..."
                  secretKey="WHATSAPP_ACCESS_TOKEN"
                  status={conn.whatsapp.access_token}
                  onDelete={deleteSecret}
                />
                <SecretInputField
                  label="WHATSAPP_PHONE_NUMBER_ID"
                  description="المعرف الرقمي لرقم الإرسال المسجل في Meta Graph API."
                  value={waPhoneId}
                  onChange={setWaPhoneId}
                  placeholder="109922334455"
                  secretKey="WHATSAPP_PHONE_NUMBER_ID"
                  status={conn.whatsapp.phone_number_id}
                  onDelete={deleteSecret}
                  isTextField
                />
                <SecretInputField
                  label="WHATSAPP_VERIFY_TOKEN"
                  description="رمز التحقق المستخدم عند تأكيد Webhook من Meta."
                  value={waVerifyToken}
                  onChange={setWaVerifyToken}
                  placeholder="Verify Token"
                  secretKey="WHATSAPP_VERIFY_TOKEN"
                  status={conn.whatsapp.verify_token}
                  onDelete={deleteSecret}
                />
                <SecretInputField
                  label="WHATSAPP_APP_SECRET"
                  description="المفتاح السري للتطبيق للتحقق من توقيع X-Hub-Signature-256."
                  value={waAppSecret}
                  onChange={setWaAppSecret}
                  placeholder="App Secret"
                  secretKey="WHATSAPP_APP_SECRET"
                  status={conn.whatsapp.app_secret}
                  onDelete={deleteSecret}
                />
                <div className="lg:col-span-2 min-w-0">
                  <SecretInputField
                    label="WHATSAPP_ALLOWED_NUMBERS"
                    description="الأرقام الدولية المصرح لها بتنفيذ الأوامر مفصولة بفاصلة."
                    value={waAllowedNumbers}
                    onChange={setWaAllowedNumbers}
                    placeholder="966500000001, 966500000002"
                    secretKey="WHATSAPP_ALLOWED_NUMBERS"
                    status={conn.whatsapp.allowed_numbers}
                    onDelete={deleteSecret}
                    isTextField
                  />
                </div>
              </>
            )}
          </div>

          {(waTestMsg || conn?.whatsapp.last_test) && (
            <div
              className={`p-3.5 rounded-lg border text-xs leading-relaxed break-words ${
                (waTestMsg?.ok ?? conn?.whatsapp.last_test?.ok)
                  ? 'bg-emerald-950/40 border-emerald-800 text-emerald-200'
                  : 'bg-amber-950/40 border-amber-800 text-amber-200'
              }`}
            >
              {waTestMsg?.text || conn?.whatsapp.last_test?.message}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={() => saveWhatsApp(true)}
              className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[40px]"
            >
              حفظ واختبار الاتصال
            </button>
            <button
              type="button"
              onClick={() => saveWhatsApp(false)}
              className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium rounded-lg cursor-pointer min-h-[40px]"
            >
              حفظ المفاتيح فقط
            </button>
          </div>

          <div className="pt-4 border-t border-slate-800 text-xs text-slate-400 space-y-1.5 leading-relaxed">
            <div className="font-semibold text-slate-200">ضوابط حماية المفاتيح</div>
            <p>
              تُشفَّر جميع المفاتيح داخل خزنة الخادم (SecretVault) ولا تُخزَّن في المتصفح أو تطبيق الهاتف، ولا تظهر في سجلات النظام أو رسائل الأخطاء.
            </p>
          </div>
        </section>
      )}
    </div>
  );
};
