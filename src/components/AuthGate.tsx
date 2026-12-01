import React, { useState } from 'react';
import { Lock, ShieldCheck } from 'lucide-react';

interface AuthGateProps {
  needsSetup: boolean;
  onAuthenticated: (token: string, username: string) => void;
}

export const AuthGate: React.FC<AuthGateProps> = ({ needsSetup, onAuthenticated }) => {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const endpoint = needsSetup ? '/api/auth/setup' : '/api/auth/login';
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        setError(data.error || 'تعذر التحقق من بيانات الدخول.');
        return;
      }
      onAuthenticated(data.token, data.username);
    } catch {
      setError('تعذر الاتصال بخادم SMC BRAIN AI.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4 sm:p-6" dir="rtl">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-xl p-6 sm:p-8 space-y-5">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 shrink-0 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
            {needsSetup ? <ShieldCheck className="w-5 h-5" /> : <Lock className="w-5 h-5" />}
          </div>
          <div className="min-w-0 flex-1">
            <h1 className="text-xl font-bold text-slate-50 leading-snug" dir="ltr">
              SMC BRAIN AI
            </h1>
            <p className="text-xs text-slate-400 mt-0.5 leading-normal">
              {needsSetup
                ? 'تهيئة حساب المسؤول للمرة الأولى'
                : 'تسجيل الدخول الآمن إلى لوحة التحكم'}
            </p>
          </div>
        </div>

        <p className="text-xs sm:text-sm text-slate-400 leading-relaxed">
          {needsSetup
            ? 'اختر كلمة مرور قوية (8 أحرف على الأقل) لتأمين الخادم وحماية إعدادات التداول الحقيقي وربط MetaTrader 5.'
            : 'أدخل بيانات الاعتماد للوصول إلى محرك التحليل وإدارة المخاطر وحالة الاتصال الحقيقية.'}
        </p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-slate-300">اسم المستخدم</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              dir="ltr"
              className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-sm text-slate-100 focus:outline-none focus:border-emerald-500 min-h-[44px]"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-slate-300">كلمة المرور</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={needsSetup ? 8 : 1}
              dir="ltr"
              className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-lg text-sm text-slate-100 focus:outline-none focus:border-emerald-500 min-h-[44px]"
              required
            />
          </div>

          {error && (
            <div className="p-3 bg-red-950/50 border border-red-800/60 rounded-lg text-xs text-red-300 leading-relaxed">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-slate-950 font-semibold text-sm rounded-lg transition-colors cursor-pointer min-h-[44px]"
          >
            {loading
              ? 'جارٍ التحقق...'
              : needsSetup
                ? 'تأمين الحساب والدخول'
                : 'دخول'}
          </button>
        </form>

        <div className="pt-4 border-t border-slate-800 flex items-center justify-between gap-3 text-xs">
          <span className="text-slate-400">تطبيق Android (APK)</span>
          <a
            href="/downloads/SMC-BRAIN-AI.apk"
            download="SMC-BRAIN-AI.apk"
            className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-emerald-300 font-medium rounded-lg transition-colors"
          >
            تنزيل التطبيق للهاتف
          </a>
        </div>
      </div>
    </div>
  );
};
