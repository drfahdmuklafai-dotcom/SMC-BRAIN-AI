# SMC BRAIN AI — التوثيق الهندسي ودليل التشغيل والنشر

## 1. البنية المعمارية وسبب اختيار التقنيات
- **محرك التحليل والخادم (`Python 3.11` + `FastAPI` / `ThreadingHTTPServer`)**: سرعة تطوير عالية، دعم رسمي لمكتبة `MetaTrader5` على Windows، وتشغيل خالٍ من التعقيد مع SQLite WAL أو PostgreSQL.
- **محرك التنفيذ (`MQL5 Expert Advisor`)**: يعمل مباشرة داخل MetaTrader 5 Desktop على Windows VPS باستخدام فئات MQL5 الرسمية (`CTrade`, `CSymbolInfo`, `CAccountInfo`, `CPositionInfo`) مع `OrderCheck()` والتحقق الفعلي من `ResultRetcode()` و`ResultDeal()`.
- **تطبيق التحكم (`Android` / `Kotlin` + `Jetpack Compose` RTL)**: واجهة عربية أصلية تدعم من اليمين لليسار بالكامل عبر 16 شاشة متكاملة مع تشفير HTTPS و`EncryptedSharedPreferences`.
- **التكامل مع واتساب (`Meta WhatsApp Business Cloud API v21.0`)**: تكامل رسمي بالكامل مع التحقق من توقيع `X-Hub-Signature-256` ومنع إعادة الإرسال (`Replay Protection`) وقائمة الأرقام المصرح بها.

---

## 2. تعليمات تثبيت MetaTrader 5 والخبير الآلي (Expert Advisor)
1. ثبّت **MetaTrader 5 Desktop** على خادم **Windows VPS** وسجّل الدخول أولاً إلى **حساب تجريبي (Demo)** للاختبار.
2. افتح مجلد بيانات MT5 عبر القائمة: `File -> Open Data Folder`.
3. انسخ ملفات الخبير الآلي إلى المسار:
   - `mt5_ea/SMC_Brain_AI.mq5` -> `MQL5/Experts/SMC_Brain_AI.mq5`
   - `mt5_ea/Include/SMCJson.mqh` -> `MQL5/Experts/Include/SMCJson.mqh`
4. افتح **MetaEditor**، افتح ملف `SMC_Brain_AI.mq5` واضغط **Compile (F7)** وتأكد من خلو السجل من الأخطاء (`0 errors`).
5. في منصة MT5 انتقل إلى: `Tools -> Options -> Expert Advisors`:
   - فعّل `Allow Algorithmic Trading`.
   - فعّل `Allow WebRequest for listed URL` وأضف رابط الخادم الآمن `https://your-smc-server.example.com` (أو `http://127.0.0.1:8000` محلياً على نفس الـ VPS).
6. اسحب الخبير الآلي `SMC_Brain_AI` إلى مخطط أي زوج مراقب، وأدخل في نافذة المدخلات:
   - `InpBackendUrl`
   - `InpBridgeSecret` (نفس القيمة المضبوطة في متغير البيئة `MT5_BRIDGE_SECRET` على الخادم — لا تكتبها في الكود).
   - تأكد من تفعيل زر **Algo Trading** في شريط MT5.

---

## 3. تعليمات تشغيل الخادم على Windows VPS
1. نفّذ السكربت `deployment/windows_vps_setup.ps1` عبر PowerShell.
2. عدّل ملف `.env` (خارج Git) وأضف:
   - `SMC_ADMIN_PASSCODE` (أو اتركه فارغاً لإعداده من شاشة التهيئة الأولى في التطبيق).
   - `MT5_BRIDGE_SECRET` (مفتاح طويل لا يقل عن 16 حرفاً).
   - مفاتيح Meta WhatsApp Cloud API (`WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_ALLOWED_NUMBERS`).
3. ضع خادم Caddy (`deployment/Caddyfile`) أو Nginx أمام المنفذ `127.0.0.1:8000` لتفعيل **HTTPS/TLS** إلزامياً قبل ربط تطبيق Android أو Webhook واتساب.

---

## 4. تعليمات بناء وتثبيت تطبيق Android
1. افتح المجلد `android_app/` داخل **Android Studio Ladybug (أو أحدث)** مع JDK 17 وAndroid SDK 35.
2. لبناء ملف APK عبر الطرفية مباشرة داخل `android_app/`:
   - للاختبار والتثبيت المباشر (Debug APK): `./gradlew testDebugUnitTest assembleDebug`
   - لبناء نسخة الإصدار المضغوطة (Release APK): `./gradlew assembleRelease` (مع إعداد توقيع Keystore).
   - لتمرير رابط خادم مخصص وقت البناء: `./gradlew assembleDebug -PSMC_SERVER_URL=https://api.your-domain.com`
3. يتوفر أيضاً مسار بناء تلقائي عبر GitHub Actions في `.github/workflows/android-apk.yml`.
4. ثبّت ملف APK على هاتف Android، وعند الفتح الأول يمكنك استخدام الرابط الافتراضي أو تعديله لرابط خادمك `https://...` ثم إكمال الإعداد أو تسجيل الدخول.

---

## 5. تعليمات ربط WhatsApp Business Cloud API
1. أنشئ تطبيقاً في **Meta for Developers** وأضف منتج **WhatsApp**.
2. انسخ `Phone Number ID` و`Permanent System User Access Token` و`App Secret`.
3. في إعدادات Webhook داخل Meta:
   - Callback URL: `https://api.your-domain.com/api/whatsapp/webhook`
   - Verify Token: نفس قيمة `WHATSAPP_VERIFY_TOKEN` في `.env`.
   - اشترك في حقل `messages`.
4. أنشئ القوالب المعتمدة (`smc_trade_signal_v1`, `smc_daily_loss_halt_v1`) داخل WhatsApp Manager للإشعارات خارج نافذة الـ 24 ساعة.

---

## 6. مرجع واجهات API الرئيسية
- `GET /api/health` — فحص حيوية الخادم.
- `GET /api/auth/status` / `POST /api/auth/setup` / `POST /api/auth/login` / `POST /api/auth/logout` — المصادقة الآمنة.
- `GET /api/dashboard` — الحالة الحقيقية للاتصال والحماية اليومية والصفقات والإشارات.
- `GET/PUT /api/config` — قراءة وتعديل إعدادات الأوضاع ورأس المال والمضاعفات والحماية.
- `POST /api/smc/analyze` — تشغيل محرك SMC على بيانات الشموع.
- `POST /api/signals/{id}/approve` & `reject` — اعتماد أو رفض الإشارات.
- `POST /api/trades/manual` & `POST /api/trades/{id}/close` — التداول اليدوي المحمي.
- `POST /api/risk/reset-daily-loss` — إعادة الضبط اليدوية للحماية اليومية بعد التوقف الإجباري.
- `GET /api/learning/report` — تقرير التعلم والأداء (للقراءة فقط).
- `POST /api/mt5-bridge/heartbeat` & `execution-report` & `candles` — مسارات جسر MetaTrader 5 المحمية بمفتاح `X-MT5-Secret`.
- `GET/POST /api/whatsapp/webhook` — Webhook الرسمي من Meta المحمي بتوقيع `X-Hub-Signature-256`.
