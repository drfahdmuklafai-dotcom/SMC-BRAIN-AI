package com.smcbrain.ai.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.smcbrain.ai.data.ScreenRoute
import com.smcbrain.ai.viewmodel.MainViewModel
import com.smcbrain.ai.viewmodel.UiState
import org.json.JSONObject

@Composable
fun AuthGateScreen(state: UiState, vm: MainViewModel) {
    var serverInput by remember(state.serverUrl) { mutableStateOf(state.serverUrl) }
    var username by remember { mutableStateOf("admin") }
    var password by remember { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .statusBarsPadding()
            .navigationBarsPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp, Alignment.CenterVertically)
    ) {
        Text("SMC BRAIN AI", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
        Text(
            if (state.needsSetup) "إعداد كلمة مرور المسؤول لأول مرة" else "تسجيل الدخول الآمن إلى الخادم",
            style = MaterialTheme.typography.bodyMedium
        )
        Spacer(Modifier.height(6.dp))
        OutlinedTextField(
            value = serverInput,
            onValueChange = { serverInput = it },
            label = { Text("رابط الخادم (HTTPS)") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )
        OutlinedButton(onClick = { vm.updateServerUrl(serverInput) }, modifier = Modifier.fillMaxWidth()) {
            Text("حفظ واختبار الاتصال")
        }
        Spacer(Modifier.height(6.dp))
        OutlinedTextField(
            value = username,
            onValueChange = { username = it },
            label = { Text("اسم المستخدم") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )
        OutlinedTextField(
            value = password,
            onValueChange = { password = it },
            label = { Text("كلمة المرور") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth()
        )
        Button(
            onClick = {
                if (state.needsSetup) vm.setupAdmin(username, password)
                else vm.login(username, password)
            },
            modifier = Modifier.fillMaxWidth()
        ) {
            Text(if (state.needsSetup) "إنشاء حساب المسؤول" else "دخول")
        }
        state.statusMessage?.let {
            Text(it, color = MaterialTheme.colorScheme.primary)
        }
        state.errorMessage?.let {
            Text(it, color = MaterialTheme.colorScheme.error)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ScreenRouterView(state: UiState, vm: MainViewModel) {
    LaunchedEffect(state.currentRoute) {
        if (state.currentRoute == ScreenRoute.AI_LEARNING || state.currentRoute == ScreenRoute.REPORTS) {
            vm.loadLearningAndReports()
        }
    }

    LazyColumn(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        state.statusMessage?.let { msg ->
            item {
                Card(modifier = Modifier.fillMaxWidth()) {
                    Text(msg, modifier = Modifier.padding(12.dp), color = MaterialTheme.colorScheme.primary)
                }
            }
        }
        state.errorMessage?.let { err ->
            item {
                Card(modifier = Modifier.fillMaxWidth()) {
                    Text(err, modifier = Modifier.padding(12.dp), color = MaterialTheme.colorScheme.error)
                }
            }
        }

        when (state.currentRoute) {
            ScreenRoute.DASHBOARD -> {
                item {
                    SectionCard("حالة النظام والاتصال الحقيقي") {
                        Text("الوضع الحالي: ${state.config.tradingMode}")
                        Text("البيئة: ${if (state.config.paperTestMode) "وضع الاختبار المعزول (Test)" else "التداول الحقيقي (Live)"}")
                        Text("اتصال MT5: ${if (state.mt5Bridge.connected) "متصل (${state.mt5Bridge.accountLogin})" else "غير متصل"}")
                        Text("الخسارة اليومية: $${state.protection.totalDailyLoss} / $${state.config.dailyLossLimitUsd}")
                        Spacer(Modifier.height(8.dp))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Button(onClick = { vm.updateConfig(JSONObject().put("trading_mode", "AUTO_EXECUTION")) }) {
                                Text("تشغيل التداول الآلي")
                            }
                            OutlinedButton(onClick = { vm.updateConfig(JSONObject().put("trading_mode", "MANUAL")) }) {
                                Text("إيقاف (يدوي)")
                            }
                        }
                    }
                }
            }

            ScreenRoute.MARKET_ANALYSIS -> {
                item {
                    SectionCard("تحليل Smart Money Concepts") {
                        Text("الأزواج المراقبة: ${state.config.monitoredPairs.joinToString(" • ")}")
                        Text("الحد الأدنى للتقييم: ${state.config.minSignalScore}/100")
                        Text("الاعتماد الحصري على: BOS / CHoCH / Liquidity Sweep / OB / FVG / Premium & Discount")
                    }
                }
            }

            ScreenRoute.MANUAL_TRADING -> {
                item { ManualOrderCard(vm) }
            }

            ScreenRoute.AUTOMATIC_TRADING -> {
                item {
                    SectionCard("التحكم في أوضاع التشغيل المتبادلة") {
                        listOf(
                            "MANUAL" to "الوضع اليدوي (إشارات فقط)",
                            "AUTO_EXECUTION" to "التنفيذ الآلي الكامل",
                            "AUTO_SIGNALS_WITH_APPROVAL" to "إشارات آلية بموافقة المستخدم"
                        ).forEach { (mode, label) ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(label, modifier = Modifier.weight(1f).padding(end = 8.dp))
                                RadioButton(
                                    selected = state.config.tradingMode == mode,
                                    onClick = { vm.updateConfig(JSONObject().put("trading_mode", mode)) }
                                )
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text("تفعيل التداول الحقيقي (يتطلب تأكيداً)", modifier = Modifier.weight(1f).padding(end = 8.dp))
                            Switch(
                                checked = state.config.liveTradingEnabled,
                                onCheckedChange = { enabled ->
                                    vm.updateConfig(
                                        JSONObject()
                                            .put("live_trading_enabled", enabled)
                                            .put("explicit_live_confirmation", enabled)
                                    )
                                }
                            )
                        }
                    }
                }
            }

            ScreenRoute.SIGNAL_APPROVAL -> {
                if (state.signals.isEmpty()) {
                    item { SectionCard("اعتماد الإشارات") { Text("لا توجد إشارات معلقة حالياً.") } }
                } else {
                    items(state.signals) { sig ->
                        SectionCard("${sig.symbol} ${sig.direction} (${sig.score}/100)") {
                            Text("المعرف: ${sig.signalId} | الإطار: ${sig.timeframe}")
                            Text("الدخول: ${sig.entryPrice} | SL: ${sig.stopLoss} | TP: ${sig.takeProfit}")
                            Text("السبب: ${sig.reasonSummary}")
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                                modifier = Modifier.fillMaxWidth()
                            ) {
                                Button(onClick = { vm.approveSignal(sig.signalId) }) { Text("موافقة وتنفيذ") }
                                OutlinedButton(onClick = { vm.rejectSignal(sig.signalId) }) { Text("رفض") }
                            }
                        }
                    }
                }
            }

            ScreenRoute.OPEN_POSITIONS -> {
                if (state.openTrades.isEmpty()) {
                    item { SectionCard("الصفقات المفتوحة") { Text("لا توجد صفقات مفتوحة.") } }
                } else {
                    items(state.openTrades) { t ->
                        SectionCard("${t.symbol} ${t.direction} (${t.lotSize} Lot)") {
                            Text("الدخول: ${t.openPrice} | الربح العائم: $${t.profitUsd}")
                            Text("النوع: ${if (t.isSystemTrade) "صفقة نظام" else "صفقة يدوية محمية"}")
                        }
                    }
                }
            }

            ScreenRoute.TRADE_HISTORY -> {
                if (state.closedTrades.isEmpty()) {
                    item { SectionCard("سجل الصفقات") { Text("لا توجد صفقات مغلقة بعد.") } }
                } else {
                    items(state.closedTrades) { t ->
                        SectionCard("${t.symbol} ${t.direction} — $${t.profitUsd}") {
                            Text("الدخول: ${t.openPrice} -> الإغلاق: ${t.closePrice ?: "-"}")
                            Text("العمولة: $${t.commission} | المبادلة: $${t.swap}")
                        }
                    }
                }
            }

            ScreenRoute.MONEY_MANAGEMENT -> {
                item {
                    SectionCard("إدارة رأس المال وحجم المخاطرة") {
                        Text("المخاطرة الحالية للصفقة: $${state.config.riskAmountUsd}")
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            listOf(1.0, 2.0, 5.0, 10.0).forEach { amt ->
                                Button(onClick = {
                                    vm.updateConfig(JSONObject().put("risk_amount_usd", amt).put("risk_preset", amt.toInt().toString()))
                                }) { Text("$${amt.toInt()}") }
                            }
                        }
                    }
                }
            }

            ScreenRoute.RISK_MANAGEMENT -> {
                item {
                    SectionCard("إدارة عدد الصفقات والمخاطر") {
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Button(onClick = { vm.updateConfig(JSONObject().put("trade_mode", "SINGLE")) }) {
                                Text("صفقة واحدة")
                            }
                            Button(onClick = { vm.updateConfig(JSONObject().put("trade_mode", "MULTIPLE").put("max_open_trades", 3)) }) {
                                Text("صفقات متعددة")
                            }
                        }
                        if (state.config.tradeMode == "MULTIPLE") {
                            Spacer(Modifier.height(8.dp))
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                                modifier = Modifier.fillMaxWidth()
                            ) {
                                listOf(2, 3, 5, 10).forEach { cnt ->
                                    OutlinedButton(onClick = { vm.updateConfig(JSONObject().put("max_open_trades", cnt)) }) {
                                        Text("$cnt")
                                    }
                                }
                            }
                        }
                    }
                }
            }

            ScreenRoute.MULTIPLIERS_SETTINGS -> {
                item {
                    SectionCard("نظام المضاعفات المقيد") {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text("تفعيل المضاعفات", modifier = Modifier.weight(1f).padding(end = 8.dp))
                            Switch(
                                checked = state.config.multipliersEnabled,
                                onCheckedChange = { vm.updateConfig(JSONObject().put("multipliers_enabled", it)) }
                            )
                        }
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            listOf(1.5, 2.0, 3.0).forEach { factor ->
                                OutlinedButton(onClick = { vm.updateConfig(JSONObject().put("multiplier_factor", factor)) }) {
                                    Text("${factor}x")
                                }
                            }
                        }
                        Text("الحد الأقصى للخطوات: ${state.config.maxMultiplierSteps} | أقصى صفقة: $${state.config.maxTradeAmountUsd}")
                        Text("أقصى خسائر متتالية: ${state.config.maxConsecutiveLosses} | أقصى تعرض: $${state.config.maxTotalExposureUsd}")
                    }
                }
            }

            ScreenRoute.DAILY_LOSS_PROTECTION -> {
                item {
                    SectionCard("الحماية اليومية من الخسارة") {
                        Text("حد الخسارة اليومية: $${state.config.dailyLossLimitUsd}")
                        Text("الخسارة المحتسبة اليوم: $${state.protection.totalDailyLoss}")
                        Text("حالة النظام: ${if (state.protection.isHalted) "متوقف إجبارياً" else "نشط"}")
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            listOf(10.0, 20.0, 50.0, 100.0).forEach { lim ->
                                OutlinedButton(onClick = { vm.updateConfig(JSONObject().put("daily_loss_limit_usd", lim)) }) {
                                    Text("$${lim.toInt()}")
                                }
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        if (state.protection.isHalted) {
                            Button(onClick = { vm.resetDailyLossProtection() }) {
                                Text("إعادة الضبط اليدوية واستئناف التداول")
                            }
                        }
                    }
                }
            }

            ScreenRoute.WHATSAPP_SETTINGS -> {
                item {
                    SectionCard("تكامل WhatsApp Business Cloud API") {
                        Text("حالة التهيئة على الخادم: ${if (state.whatsappConfigured) "مهيأ عبر Meta Cloud API" else "بانتظار مفاتيح Meta في الخادم"}")
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text("تفعيل إشعارات واتساب", modifier = Modifier.weight(1f).padding(end = 8.dp))
                            Switch(
                                checked = state.config.whatsappNotificationsEnabled,
                                onCheckedChange = { vm.updateConfig(JSONObject().put("whatsapp_notifications_enabled", it)) }
                            )
                        }
                        Text("الأوامر المدعومة: APPROVE / REJECT / START / STOP / STATUS / OPEN TRADES")
                    }
                }
            }

            ScreenRoute.AI_LEARNING -> {
                item {
                    SectionCard("محرك التعلم والتحليل الإحصائي (للقراءة فقط)") {
                        Text("إجمالي الصفقات المغلقة: ${state.learningReport.totalClosedTrades}")
                        Text("كفاية البيانات (>= 30): ${if (state.learningReport.dataSufficient) "نعم" else "لا — البيانات غير كافية بعد"}")
                        state.learningReport.recommendations.forEach { rec -> Text("• $rec") }
                    }
                }
            }

            ScreenRoute.REPORTS -> {
                item {
                    SectionCard("التقارير المالية والأداء") {
                        Text("نسبة النجاح: ${state.learningReport.winRate}%")
                        Text("معامل الربح (Profit Factor): ${state.learningReport.profitFactor}")
                        Text("صافي الربح: $${state.learningReport.netProfitUsd}")
                    }
                }
            }

            ScreenRoute.MT5_CONNECTION -> {
                item {
                    SectionCard("حالة اتصال MetaTrader 5 الحقيقي") {
                        Text("الحالة: ${if (state.mt5Bridge.connected) "متصل بالخبير الآلي" else "غير متصل — تحقق من تشغيل EA"}")
                        Text("الحساب: ${state.mt5Bridge.accountLogin.ifBlank { "-" }} | الخادم: ${state.mt5Bridge.serverName.ifBlank { "-" }}")
                        Text("الرصيد: $${state.mt5Bridge.balance} | السيولة: $${state.mt5Bridge.equity}")
                        Text("آخر نبضة اتصال: ${state.mt5Bridge.lastHeartbeatAt.ifBlank { "لم تتصل بعد" }}")
                    }
                }
            }

            ScreenRoute.CONNECTIONS_SETTINGS -> {
                item {
                    ConnectionsSettingsContent(state, vm)
                }
            }

            ScreenRoute.SECURITY_SETTINGS -> {
                item {
                    SectionCard("إعدادات الأمان والنسخ الاحتياطي") {
                        Text("التشفير الإلزامي: HTTPS / TLS")
                        Text("صلاحيات السحب المالي: معطلة كلياً في النظام")
                        Spacer(Modifier.height(8.dp))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Button(onClick = { vm.triggerBackup() }) { Text("إنشاء نسخة احتياطية لقاعدة البيانات") }
                            OutlinedButton(onClick = { vm.logout() }) { Text("تسجيل الخروج الآمن") }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ConnectionsSettingsContent(state: UiState, vm: MainViewModel) {
    LaunchedEffect(Unit) { vm.loadConnectionsStatus() }
    val conn = state.connectionsStatus

    var mt5Secret by remember { mutableStateOf("") }
    var backendUrl by remember(conn?.mt5?.backendUrl) {
        mutableStateOf(conn?.mt5?.backendUrl?.ifBlank { state.serverUrl } ?: state.serverUrl)
    }
    var geminiKey by remember { mutableStateOf("") }
    var waToken by remember { mutableStateOf("") }
    var waPhoneId by remember { mutableStateOf("") }
    var waVerifyToken by remember { mutableStateOf("") }
    var waAppSecret by remember { mutableStateOf("") }
    var waAllowedNumbers by remember { mutableStateOf("") }

    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionCard("1. ربط MetaTrader 5") {
            Text("حالة اتصال MT5: ${if (conn?.mt5?.connected == true) "متصل (${conn.mt5.accountLogin})" else "غير متصل"}")
            Text("حالة استقبال الأسعار: ${if (conn?.mt5?.priceFeedActive == true) "نشط (${conn.mt5.freshSymbolsCount} أزواج)" else "غير نشط"}")
            Text("آخر نبضة: ${conn?.mt5?.lastHeartbeatAt?.ifBlank { "لم تتصل بعد" } ?: "لم تتصل بعد"}")
            Spacer(Modifier.height(6.dp))
            OutlinedTextField(
                value = backendUrl,
                onValueChange = { backendUrl = it },
                label = { Text("عنوان خادم Backend") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
            OutlinedTextField(
                value = mt5Secret,
                onValueChange = { mt5Secret = it },
                label = { Text("MT5_BRIDGE_SECRET") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth()
            )
            VaultSecretRow("MT5_BRIDGE_SECRET", conn?.mt5?.secretStatus, vm)
            Spacer(Modifier.height(8.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Button(onClick = {
                    vm.saveMt5Connection(backendUrl, mt5Secret)
                    mt5Secret = ""
                }) { Text("حفظ الإعدادات") }
                OutlinedButton(onClick = { vm.testMt5Connection() }) { Text("اختبار الاتصال") }
            }
        }

        SectionCard("2. إعدادات Gemini AI") {
            Text(
                "الحالة: ${
                    when {
                        conn?.gemini?.lastTest?.ok == true -> "متصل (${conn.gemini.model})"
                        conn?.gemini?.configured == true -> "مهيأ — اضغط اختبار"
                        else -> "غير مهيأ"
                    }
                }"
            )
            Text("تحليل وتفسير SMC فقط دون تجاوز قواعد إدارة المخاطر.")
            OutlinedTextField(
                value = geminiKey,
                onValueChange = { geminiKey = it },
                label = { Text("GEMINI_API_KEY") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth()
            )
            VaultSecretRow("GEMINI_API_KEY", conn?.gemini?.secretStatus, vm)
            Spacer(Modifier.height(8.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Button(onClick = {
                    vm.saveGeminiKey(geminiKey)
                    geminiKey = ""
                }) { Text("حفظ المفتاح") }
                OutlinedButton(onClick = { vm.testGeminiConnection() }) { Text("اختبار الاتصال") }
            }
        }

        SectionCard("3. إعدادات WhatsApp Business") {
            Text(
                "الحالة: ${
                    when {
                        conn?.whatsapp?.lastTest?.ok == true -> "متصل بـ Meta Cloud API"
                        conn?.whatsapp?.configured == true -> "مفاتيح محفوظة"
                        else -> "غير مهيأ (اختياري)"
                    }
                }"
            )
            OutlinedTextField(
                value = waToken,
                onValueChange = { waToken = it },
                label = { Text("WHATSAPP_ACCESS_TOKEN") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth()
            )
            VaultSecretRow("WHATSAPP_ACCESS_TOKEN", conn?.whatsapp?.accessToken, vm)
            OutlinedTextField(
                value = waPhoneId,
                onValueChange = { waPhoneId = it },
                label = { Text("WHATSAPP_PHONE_NUMBER_ID") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
            VaultSecretRow("WHATSAPP_PHONE_NUMBER_ID", conn?.whatsapp?.phoneNumberId, vm)
            OutlinedTextField(
                value = waVerifyToken,
                onValueChange = { waVerifyToken = it },
                label = { Text("WHATSAPP_VERIFY_TOKEN") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth()
            )
            VaultSecretRow("WHATSAPP_VERIFY_TOKEN", conn?.whatsapp?.verifyToken, vm)
            OutlinedTextField(
                value = waAppSecret,
                onValueChange = { waAppSecret = it },
                label = { Text("WHATSAPP_APP_SECRET") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth()
            )
            VaultSecretRow("WHATSAPP_APP_SECRET", conn?.whatsapp?.appSecret, vm)
            OutlinedTextField(
                value = waAllowedNumbers,
                onValueChange = { waAllowedNumbers = it },
                label = { Text("WHATSAPP_ALLOWED_NUMBERS") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
            VaultSecretRow("WHATSAPP_ALLOWED_NUMBERS", conn?.whatsapp?.allowedNumbers, vm)
            Spacer(Modifier.height(8.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Button(onClick = {
                    vm.saveWhatsAppConnection(waToken, waPhoneId, waVerifyToken, waAppSecret, waAllowedNumbers, true)
                    waToken = ""; waPhoneId = ""; waVerifyToken = ""; waAppSecret = ""; waAllowedNumbers = ""
                }) { Text("حفظ واختبار الاتصال") }
                OutlinedButton(onClick = {
                    vm.saveWhatsAppConnection(waToken, waPhoneId, waVerifyToken, waAppSecret, waAllowedNumbers, false)
                    waToken = ""; waPhoneId = ""; waVerifyToken = ""; waAppSecret = ""; waAllowedNumbers = ""
                }) { Text("حفظ فقط") }
            }
        }

        SectionCard("4. ضوابط الأمان وحماية المفاتيح") {
            Text("• تخزن جميع المفاتيح مشفرة في الخادم فقط ولا تحفظ داخل التطبيق.")
            Text("• تخفى المفاتيح بعد الحفظ وتظهر مقنعة مع إمكانية التعديل والحذف.")
            Text("• لا تكتب أي مفاتيح سرية داخل سجلات النظام أو رسائل الأخطاء.")
        }
    }
}

@Composable
private fun VaultSecretRow(
    secretKey: String,
    status: com.smcbrain.ai.data.VaultSecretStatusDto?,
    vm: MainViewModel
) {
    if (status?.configured == true) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                "محفوظ ومخفي (${status.masked})",
                modifier = Modifier.weight(1f).padding(end = 8.dp)
            )
            if (status.source == "vault") {
                TextButton(onClick = { vm.deleteVaultSecret(secretKey) }) {
                    Text("حذف", color = MaterialTheme.colorScheme.error)
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ManualOrderCard(vm: MainViewModel) {
    var symbol by remember { mutableStateOf("EURUSD") }
    var entry by remember { mutableStateOf("1.08500") }
    var sl by remember { mutableStateOf("1.08300") }
    var tp by remember { mutableStateOf("1.09000") }

    SectionCard("تنفيذ صفقة يدوية محمية بإدارة المخاطر") {
        OutlinedTextField(value = symbol, onValueChange = { symbol = it }, singleLine = true, label = { Text("الزوج") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(value = entry, onValueChange = { entry = it }, singleLine = true, label = { Text("سعر الدخول") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(value = sl, onValueChange = { sl = it }, singleLine = true, label = { Text("وقف الخسارة (SL)") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(value = tp, onValueChange = { tp = it }, singleLine = true, label = { Text("جني الأرباح (TP)") }, modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(8.dp))
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth()
        ) {
            Button(onClick = {
                vm.placeManualOrder(symbol, "BUY", entry.toDoubleOrNull() ?: 0.0, sl.toDoubleOrNull() ?: 0.0, tp.toDoubleOrNull() ?: 0.0)
            }) { Text("شراء BUY") }
            Button(onClick = {
                vm.placeManualOrder(symbol, "SELL", entry.toDoubleOrNull() ?: 0.0, sl.toDoubleOrNull() ?: 0.0, tp.toDoubleOrNull() ?: 0.0)
            }) { Text("بيع SELL") }
        }
    }
}

@Composable
private fun SectionCard(title: String, content: @Composable ColumnScope.() -> Unit) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            HorizontalDivider()
            content()
        }
    }
}
