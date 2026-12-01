import React, { useEffect, useState } from 'react';
import type { AuditLogRecord, DashboardPayload, LearningReport } from '../types';

interface Props {
  screen: 'ai_learning' | 'notifications_settings' | 'audit_logs' | 'general_settings';
  dashboard: DashboardPayload;
  apiCall: <T = unknown>(method: string, path: string, body?: unknown) => Promise<T>;
  onRefresh: () => Promise<void>;
  onLogout: () => void;
  notify: (msg: string, isError?: boolean) => void;
}

export const SystemAndLogsScreens: React.FC<Props> = ({
  screen,
  dashboard,
  apiCall,
  onRefresh,
  onLogout,
  notify,
}) => {
  const { config, whatsapp_configured } = dashboard;

  const [learningReport, setLearningReport] = useState<LearningReport | null>(null);
  const [waStatus, setWaStatus] = useState<any>(null);
  const [waPhone, setWaPhone] = useState('');
  const [auditLogs, setAuditLogs] = useState<AuditLogRecord[]>([]);
  const [severityFilter, setSeverityFilter] = useState<'ALL' | 'CRITICAL' | 'WARNING' | 'INFO'>('ALL');

  useEffect(() => {
    if (screen === 'ai_learning') {
      apiCall<{ report: LearningReport }>('GET', '/api/learning/report')
        .then((res) => setLearningReport(res.report))
        .catch((e) => notify(e.message, true));
    } else if (screen === 'notifications_settings') {
      apiCall('GET', '/api/whatsapp/status')
        .then((res) => setWaStatus(res))
        .catch((e) => notify(e.message, true));
    } else if (screen === 'audit_logs') {
      apiCall<{ logs: AuditLogRecord[] }>('GET', '/api/security/audit-logs')
        .then((res) => setAuditLogs(res.logs))
        .catch((e) => notify(e.message, true));
    }
  }, [screen, apiCall, notify]);

  const updateConfig = async (patch: Record<string, unknown>, msg: string) => {
    try {
      await apiCall('PUT', '/api/config', patch);
      await onRefresh();
      notify(msg);
    } catch (e: any) {
      notify(e.message, true);
    }
  };

  if (screen === 'ai_learning') {
    return (
      <div className="space-y-6">
        {learningReport ? (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 min-w-0 space-y-1">
                <div className="text-xs text-slate-400">الصفقات المغلقة</div>
                <div className="text-xl font-bold font-mono-tabular text-slate-50">
                  {learningReport.total_closed_trades}
                </div>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 min-w-0 space-y-1">
                <div className="text-xs text-slate-400">نسبة النجاح</div>
                <div className="text-xl font-bold font-mono-tabular text-slate-50">
                  {learningReport.win_rate}%
                </div>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 min-w-0 space-y-1">
                <div className="text-xs text-slate-400">معامل الربح (Profit Factor)</div>
                <div className="text-xl font-bold font-mono-tabular text-slate-50">
                  {learningReport.profit_factor}
                </div>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 min-w-0 space-y-1">
                <div className="text-xs text-slate-400">صافي النتيجة</div>
                <div
                  className={`text-xl font-bold font-mono-tabular ${
                    learningReport.net_profit_usd >= 0 ? 'text-emerald-400' : 'text-red-400'
                  }`}
                >
                  ${learningReport.net_profit_usd.toFixed(2)}
                </div>
              </div>
            </div>

            <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-3">
              <div className="border-b border-slate-800 pb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-slate-100 leading-snug min-w-0">
                  تقييم الأداء الإحصائي (استشاري للقراءة فقط)
                </h2>
                <span
                  className={`text-xs font-semibold shrink-0 ${
                    learningReport.data_sufficient ? 'text-emerald-400' : 'text-amber-400'
                  }`}
                >
                  <span className="font-mono-tabular">
                    {learningReport.total_closed_trades} / {learningReport.min_required_trades}
                  </span>{' '}
                  صفقة مغلقة
                </span>
              </div>
              <p className="text-xs text-slate-400 leading-relaxed">
                {learningReport.data_sufficient
                  ? 'البيانات كافية لاستخلاص مؤشرات إحصائية دون تعديل تلقائي لإعدادات المخاطرة.'
                  : 'البيانات غير كافية بعد لإصدار أحكام إحصائية قطعية (الحد الأدنى 30 صفقة مغلقة).'}
              </p>
              <div className="space-y-1.5 pt-1">
                {learningReport.recommendations.map((rec, i) => (
                  <p key={i} className="text-xs text-slate-200 leading-relaxed break-words">
                    • {rec}
                  </p>
                ))}
              </div>
            </section>
          </>
        ) : (
          <p className="text-xs text-slate-400">جارٍ تحميل تقرير التعلم الذكي والأداء...</p>
        )}
      </div>
    );
  }

  if (screen === 'notifications_settings') {
    return (
      <div className="space-y-6">
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-5">
          <div className="border-b border-slate-800 pb-3 space-y-1">
            <h2 className="text-base font-semibold text-slate-100 leading-snug">
              التنبيهات والإشعارات عبر WhatsApp Business
            </h2>
            <p className="text-xs text-slate-400 leading-relaxed">
              تُدار مفاتيح الربط السرية من صفحة «إعدادات الربط»، وهنا تتحكم بتشغيل الإشعارات واختبار الإرسال.
            </p>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 py-2 border-b border-slate-800 text-xs">
            <span className="text-slate-300">حالة مفاتيح Meta Cloud API</span>
            <span className={whatsapp_configured ? 'text-emerald-400 font-semibold' : 'text-amber-400 font-semibold'}>
              {whatsapp_configured ? 'مهيأ على الخادم' : 'غير مضبوط (اختياري)'}
            </span>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0 flex-1 space-y-0.5">
              <div className="text-xs font-semibold text-slate-200">تفعيل إرسال التنبيهات</div>
              <p className="text-xs text-slate-400 leading-relaxed">
                إرسال إشعارات الصفقات والإشارات وتجاوز حد الخسارة.
              </p>
            </div>
            <button
              type="button"
              onClick={() =>
                updateConfig(
                  { whatsapp_notifications_enabled: !config.whatsapp_notifications_enabled },
                  'تم تحديث حالة إشعارات واتساب.'
                )
              }
              className={`px-4 py-2 text-xs rounded-lg cursor-pointer shrink-0 min-h-[40px] ${
                config.whatsapp_notifications_enabled
                  ? 'bg-emerald-600 text-slate-950 font-bold'
                  : 'bg-slate-800 text-slate-200'
              }`}
            >
              {config.whatsapp_notifications_enabled ? 'مفعّل' : 'معطّل'}
            </button>
          </div>

          <div className="p-3.5 bg-slate-950 border border-slate-800 rounded-lg text-xs text-slate-300 leading-relaxed break-words">
            الأوامر المدعومة:{' '}
            <span className="font-mono-tabular text-slate-200">
              APPROVE SIGNAL_ID · REJECT SIGNAL_ID · START · STOP · STATUS · OPEN TRADES
            </span>
          </div>

          <div className="flex flex-col sm:flex-row gap-3">
            <input
              placeholder="966500000001"
              value={waPhone}
              onChange={(e) => setWaPhone(e.target.value)}
              dir="ltr"
              className="flex-1 min-w-0 px-3 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono-tabular text-slate-100 min-h-[44px]"
            />
            <button
              type="button"
              onClick={async () => {
                try {
                  await apiCall('POST', '/api/whatsapp/test-send', { phone: waPhone });
                  notify('تم إرسال رسالة الاختبار عبر Meta Cloud API.');
                } catch (e: any) {
                  notify(e.message, true);
                }
              }}
              className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium rounded-lg cursor-pointer shrink-0 min-h-[44px]"
            >
              إرسال رسالة اختبار
            </button>
          </div>

          {waStatus?.recent_messages?.length > 0 && (
            <div className="pt-3 border-t border-slate-800 space-y-1.5 text-xs text-slate-400">
              <div className="text-slate-200 font-semibold">آخر الرسائل المسجلة:</div>
              {waStatus.recent_messages.slice(0, 8).map((m: any) => (
                <div key={m.id} className="font-mono-tabular break-all">
                  {m.created_at} · {m.direction} · {m.phone_number} · {m.command_or_type} · {m.status}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    );
  }

  if (screen === 'audit_logs') {
    const filteredLogs = auditLogs.filter((l) =>
      severityFilter === 'ALL' ? true : l.severity === severityFilter
    );

    return (
      <div className="space-y-6">
        <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-800 pb-3">
            <div className="min-w-0 flex-1 space-y-0.5">
              <h2 className="text-base font-semibold text-slate-100 leading-snug">
                سجل الأحداث والأخطاء (<span className="font-mono-tabular">{filteredLogs.length}</span>)
              </h2>
              <p className="text-xs text-slate-400 leading-relaxed">
                يسجل محاولات الدخول، وتغييرات الإعدادات، وتنبيهات الحماية دون حفظ أي مفاتيح سرية.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5 shrink-0">
              {(['ALL', 'CRITICAL', 'WARNING', 'INFO'] as const).map((sev) => (
                <button
                  key={sev}
                  type="button"
                  onClick={() => setSeverityFilter(sev)}
                  className={`px-3 py-1.5 text-xs rounded-lg cursor-pointer min-h-[36px] ${
                    severityFilter === sev
                      ? 'bg-emerald-600 text-slate-950 font-bold'
                      : 'bg-slate-950 border border-slate-800 text-slate-300'
                  }`}
                >
                  {sev === 'ALL' ? 'الكل' : sev}
                </button>
              ))}
            </div>
          </div>

          {filteredLogs.length === 0 ? (
            <p className="text-xs text-slate-400 py-4">لا توجد أحداث مسجلة ضمن هذا التصنيف.</p>
          ) : (
            <>
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-xs text-right">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="p-3">الوقت</th>
                      <th className="p-3">الفاعل</th>
                      <th className="p-3">الإجراء</th>
                      <th className="p-3">المورد</th>
                      <th className="p-3">المستوى</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800 font-mono-tabular">
                    {filteredLogs.map((l) => (
                      <tr key={l.id} className="hover:bg-slate-800/40">
                        <td className="p-3 text-slate-400">{l.created_at}</td>
                        <td className="p-3">
                          {l.actor} ({l.actor_type})
                        </td>
                        <td className="p-3 text-slate-100">{l.action}</td>
                        <td className="p-3">{l.resource}</td>
                        <td
                          className={`p-3 font-semibold ${
                            l.severity === 'CRITICAL'
                              ? 'text-red-400'
                              : l.severity === 'WARNING'
                                ? 'text-amber-400'
                                : 'text-slate-300'
                          }`}
                        >
                          {l.severity}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="md:hidden space-y-3">
                {filteredLogs.map((l) => (
                  <div key={l.id} className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-bold">
                      <span className="text-slate-100 font-mono-tabular break-all min-w-0">{l.action}</span>
                      <span
                        className={`font-mono-tabular shrink-0 ${
                          l.severity === 'CRITICAL'
                            ? 'text-red-400'
                            : l.severity === 'WARNING'
                              ? 'text-amber-400'
                              : 'text-slate-300'
                        }`}
                      >
                        {l.severity}
                      </span>
                    </div>
                    <div className="text-slate-400 font-mono-tabular break-all">
                      {l.actor} · {l.resource}
                    </div>
                    <div className="text-slate-500 font-mono-tabular">{l.created_at}</div>
                  </div>
                ))}
              </div>
            </>
          )}
        </section>
      </div>
    );
  }

  // general_settings
  return (
    <div className="space-y-6">
      <section className="bg-slate-900 border border-slate-800 rounded-xl p-5 sm:p-6 space-y-4">
        <div className="border-b border-slate-800 pb-3 space-y-1">
          <h2 className="text-base font-semibold text-slate-100 leading-snug">النسخ الاحتياطي وإعدادات الأمان العامة</h2>
          <p className="text-xs text-slate-400 leading-relaxed">
            التحقق من ضوابط النظام، وأخذ نسخة احتياطية فورية لقاعدة البيانات، وتسجيل الخروج الآمن.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
          <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1 min-w-0">
            <div className="text-slate-400">بيئة التشغيل الحالية</div>
            <div className="font-bold text-slate-100 leading-snug">
              {config.paper_test_mode ? 'PAPER TEST (آمن)' : 'LIVE TRADING'}
            </div>
          </div>
          <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1 min-w-0">
            <div className="text-slate-400">صلاحيات السحب المالي</div>
            <div className="font-bold text-emerald-400 leading-snug">معطلة كلياً في التطبيق</div>
          </div>
          <div className="p-4 bg-slate-950 border border-slate-800 rounded-lg space-y-1 min-w-0">
            <div className="text-slate-400">حماية المفاتيح السرية</div>
            <div className="font-bold text-emerald-400 leading-snug">SecretVault مشفر على الخادم</div>
          </div>
        </div>

        <div className="flex flex-wrap gap-3 pt-1">
          <button
            type="button"
            onClick={async () => {
              try {
                const res = await apiCall<{ backup_file: string }>('POST', '/api/security/backup', {});
                notify(`تم إنشاء نسخة احتياطية: ${res.backup_file}`);
              } catch (e: any) {
                notify(e.message, true);
              }
            }}
            className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs rounded-lg cursor-pointer min-h-[42px]"
          >
            إنشاء نسخة احتياطية لقاعدة البيانات
          </button>
          <a
            href="/downloads/SMC-BRAIN-AI.apk"
            download="SMC-BRAIN-AI.apk"
            className="inline-flex items-center justify-center px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-emerald-300 text-xs font-semibold rounded-lg min-h-[42px]"
          >
            تحميل تطبيق الأندرويد (APK)
          </a>
          <button
            type="button"
            onClick={onLogout}
            className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium rounded-lg cursor-pointer min-h-[42px]"
          >
            تسجيل الخروج الآمن
          </button>
        </div>
      </section>
    </div>
  );
};
