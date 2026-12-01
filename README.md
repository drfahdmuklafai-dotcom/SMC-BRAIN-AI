# SMC BRAIN AI

نظام تداول حقيقي متكامل يعتمد حصراً على **Smart Money Concepts (SMC)** مع تنفيذ فعلي عبر **MetaTrader 5 (MQL5 Expert Advisor)**، وخادم تحليل وإدارة مخاطر بلغة **Python**، وتطبيق **Android** بواجهة عربية **RTL**، وتكامل رسمي مع **Meta WhatsApp Business Cloud API**.

## هيكل المشروع
- `smc_engine/` — محرك تحليل SMC الحقيقي (Market Structure, BOS, CHoCH, Liquidity Sweeps, EQH/EQL, Order Blocks, FVG, Premium/Discount/Equilibrium, MTF Alignment, Scoring).
- `risk_management/` — حساب اللوت وفق شروط الوسيط، المضاعفات المقيدة، حد الصفقات المتبادل، والحماية اليومية الدائمة مع حماية الصفقات اليدوية.
- `trade_execution/` — إدارة أوضاع التشغيل المتبادلة، منع تكرار الأوامر، وجسر تنفيذ MT5 والتحقق الفعلي.
- `mt5_ea/` — الخبير الآلي الحقيقي `SMC_Brain_AI.mq5` بلغة MQL5.
- `backend/` — واجهة API الآمنة (`core.py`, `security.py`, `fastapi_app.py`, `server.py`, `requirements.txt`).
- `database/` — مخطط SQLite/SQL وطبقة الاستعلامات المعلّمة والنسخ الاحتياطي.
- `whatsapp_integration/` — تكامل Meta WhatsApp Cloud API الرسمي.
- `learning_engine/` — تحليل أداء الإشارات والصفقات (للقراءة فقط مع اشتراط كفاية البيانات).
- `android_app/` — مشروع Android Kotlin + Jetpack Compose كامل بـ 16 شاشة عربية RTL.
- `tests/` — اختبارات الوحدات والتكامل والأمان.
- `deployment/` — ملفات Docker وCaddy TLS وسكربت نشر Windows VPS.
- `documentation/` — دليل التثبيت والتشغيل والربط الكامل.

## تشغيل الاختبارات الآلية
```bash
python3 -m unittest discover -s tests -v
```
