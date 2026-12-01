package com.smcbrain.ai.viewmodel

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.smcbrain.ai.data.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

data class UiState(
    val serverUrl: String = "",
    val authenticated: Boolean = false,
    val needsSetup: Boolean = false,
    val currentRoute: ScreenRoute = ScreenRoute.DASHBOARD,
    val loading: Boolean = false,
    val statusMessage: String? = null,
    val errorMessage: String? = null,
    val config: SystemConfigDto = SystemConfigDto(),
    val protection: DailyProtectionDto = DailyProtectionDto(),
    val mt5Bridge: Mt5BridgeDto = Mt5BridgeDto(),
    val signals: List<SignalDto> = emptyList(),
    val openTrades: List<TradeDto> = emptyList(),
    val closedTrades: List<TradeDto> = emptyList(),
    val learningReport: LearningReportDto = LearningReportDto(),
    val auditLogs: List<AuditLogDto> = emptyList(),
    val whatsappConfigured: Boolean = false,
    val connectionsStatus: ConnectionsStatusDto? = null
)

class MainViewModel(app: Application) : AndroidViewModel(app) {
    private val api = ApiClient(app.applicationContext)

    private val _state = MutableStateFlow(UiState(serverUrl = api.getServerUrl()))
    val state: StateFlow<UiState> = _state.asStateFlow()

    init {
        checkAuthStatus()
    }

    fun navigate(route: ScreenRoute) {
        _state.update { it.copy(currentRoute = route, statusMessage = null, errorMessage = null) }
        refreshDashboard()
    }

    fun updateServerUrl(url: String) {
        runCatching { api.setServerUrl(url) }
            .onSuccess { normalized ->
                _state.update { it.copy(serverUrl = normalized, statusMessage = "تم حفظ رابط الخادم الآمن.", errorMessage = null) }
                checkAuthStatus()
            }
            .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
    }

    fun checkAuthStatus() {
        viewModelScope.launch {
            _state.update { it.copy(loading = true) }
            api.request("GET", "/api/auth/status")
                .onSuccess { res ->
                    val needsSetup = res.optBoolean("needs_setup", false)
                    val authed = res.optBoolean("authenticated", false)
                    _state.update { it.copy(loading = false, needsSetup = needsSetup, authenticated = authed) }
                    if (authed) refreshDashboard()
                }
                .onFailure { e ->
                    _state.update { it.copy(loading = false, errorMessage = "تعذر الاتصال بالخادم: ${e.message}") }
                }
        }
    }

    fun setupAdmin(username: String, password: String) {
        viewModelScope.launch {
            val body = JSONObject().put("username", username).put("password", password)
            api.request("POST", "/api/auth/setup", body)
                .onSuccess { res ->
                    api.setSessionToken(res.getString("token"))
                    _state.update { it.copy(authenticated = true, needsSetup = false, errorMessage = null) }
                    refreshDashboard()
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun login(username: String, password: String) {
        viewModelScope.launch {
            val body = JSONObject().put("username", username).put("password", password)
            api.request("POST", "/api/auth/login", body)
                .onSuccess { res ->
                    api.setSessionToken(res.getString("token"))
                    _state.update { it.copy(authenticated = true, errorMessage = null) }
                    refreshDashboard()
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun logout() {
        viewModelScope.launch {
            api.request("POST", "/api/auth/logout", JSONObject())
            api.setSessionToken(null)
            _state.update { it.copy(authenticated = false) }
        }
    }

    fun refreshDashboard() {
        if (!api.hasSession()) return
        viewModelScope.launch {
            api.request("GET", "/api/dashboard")
                .onSuccess { res ->
                    val cfg = ApiClient.parseConfig(res.getJSONObject("config"))
                    val protObj = res.getJSONObject("daily_protection")
                    val prot = DailyProtectionDto(
                        isHalted = protObj.optInt("is_halted", 0) == 1,
                        haltReason = protObj.optString("halt_reason", ""),
                        realizedPnlToday = protObj.optDouble("realized_pnl_today", 0.0),
                        floatingPnl = protObj.optDouble("floating_pnl", 0.0),
                        commissionToday = protObj.optDouble("commission_today", 0.0),
                        swapToday = protObj.optDouble("swap_today", 0.0),
                        totalDailyLoss = protObj.optDouble("total_daily_loss", 0.0),
                        consecutiveLosses = protObj.optInt("consecutive_losses", 0),
                        currentMultiplierStep = protObj.optInt("current_multiplier_step", 0),
                        resetRequired = protObj.optInt("reset_required", 0) == 1
                    )
                    val mt5Obj = res.getJSONObject("mt5_bridge")
                    val mt5 = Mt5BridgeDto(
                        connected = mt5Obj.optBoolean("connected", false),
                        accountLogin = mt5Obj.optString("account_login", ""),
                        serverName = mt5Obj.optString("server_name", ""),
                        brokerCompany = mt5Obj.optString("broker_company", ""),
                        accountCurrency = mt5Obj.optString("account_currency", "USD"),
                        balance = mt5Obj.optDouble("balance", 0.0),
                        equity = mt5Obj.optDouble("equity", 0.0),
                        freeMargin = mt5Obj.optDouble("free_margin", 0.0),
                        marginLevel = mt5Obj.optDouble("margin_level", 0.0),
                        isDemo = mt5Obj.optInt("is_demo", 1) == 1,
                        lastHeartbeatAt = mt5Obj.optString("last_heartbeat_at", "")
                    )
                    val openList = parseTrades(res.getJSONArray("open_trades"))
                    val closedList = parseTrades(res.getJSONArray("recent_closed_trades"))
                    val sigList = parseSignals(res.getJSONArray("pending_signals"))

                    _state.update {
                        it.copy(
                            config = cfg,
                            protection = prot,
                            mt5Bridge = mt5,
                            openTrades = openList,
                            closedTrades = closedList,
                            signals = sigList,
                            whatsappConfigured = res.optBoolean("whatsapp_configured", false)
                        )
                    }
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun updateConfig(patch: JSONObject) {
        viewModelScope.launch {
            api.request("PUT", "/api/config", patch)
                .onSuccess { res ->
                    val cfg = ApiClient.parseConfig(res.getJSONObject("config"))
                    _state.update { it.copy(config = cfg, statusMessage = "تم تحديث الإعدادات بنجاح.", errorMessage = null) }
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun approveSignal(signalId: String) {
        viewModelScope.launch {
            api.request("POST", "/api/signals/$signalId/approve", JSONObject())
                .onSuccess {
                    _state.update { it.copy(statusMessage = "تم اعتماد وتنفيذ الإشارة $signalId") }
                    refreshDashboard()
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun rejectSignal(signalId: String) {
        viewModelScope.launch {
            api.request("POST", "/api/signals/$signalId/reject", JSONObject())
                .onSuccess {
                    _state.update { it.copy(statusMessage = "تم رفض الإشارة $signalId") }
                    refreshDashboard()
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun placeManualOrder(symbol: String, direction: String, entry: Double, sl: Double, tp: Double) {
        viewModelScope.launch {
            val body = JSONObject()
                .put("symbol", symbol)
                .put("direction", direction)
                .put("entry_price", entry)
                .put("stop_loss", sl)
                .put("take_profit", tp)
            api.request("POST", "/api/trades/manual", body)
                .onSuccess { res ->
                    _state.update { it.copy(statusMessage = "تم إرسال الأمر (${res.optString("order_id")})") }
                    refreshDashboard()
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun resetDailyLossProtection() {
        viewModelScope.launch {
            api.request("POST", "/api/risk/reset-daily-loss", JSONObject().put("confirm", true))
                .onSuccess {
                    _state.update { it.copy(statusMessage = "تمت إعادة ضبط الحماية اليومية يدوياً.") }
                    refreshDashboard()
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun loadLearningAndReports() {
        viewModelScope.launch {
            api.request("GET", "/api/learning/report")
                .onSuccess { res ->
                    val r = res.getJSONObject("report")
                    val recsArr = r.optJSONArray("recommendations") ?: JSONArray()
                    val recs = (0 until recsArr.length()).map { recsArr.getString(it) }
                    _state.update {
                        it.copy(
                            learningReport = LearningReportDto(
                                totalClosedTrades = r.optInt("total_closed_trades", 0),
                                wins = r.optInt("wins", 0),
                                losses = r.optInt("losses", 0),
                                winRate = r.optDouble("win_rate", 0.0),
                                profitFactor = r.optDouble("profit_factor", 0.0),
                                netProfitUsd = r.optDouble("net_profit_usd", 0.0),
                                dataSufficient = r.optBoolean("data_sufficient", false),
                                recommendations = recs
                            )
                        )
                    }
                }
        }
    }

    fun triggerBackup() {
        viewModelScope.launch {
            api.request("POST", "/api/security/backup", JSONObject())
                .onSuccess { res ->
                    _state.update { it.copy(statusMessage = "تم إنشاء نسخة احتياطية: ${res.optString("backup_file")}") }
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun loadConnectionsStatus() {
        if (!api.hasSession()) return
        viewModelScope.launch {
            api.request("GET", "/api/connections/status")
                .onSuccess { res ->
                    _state.update { it.copy(connectionsStatus = ApiClient.parseConnectionsStatus(res), errorMessage = null) }
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun saveMt5Connection(backendUrl: String, mt5Secret: String) {
        viewModelScope.launch {
            val body = JSONObject()
                .put("backend_url", backendUrl.trim())
                .put("mt5_bridge_secret", mt5Secret.trim())
            api.request("PUT", "/api/connections/mt5", body)
                .onSuccess { res ->
                    val connObj = res.optJSONObject("connections")
                    _state.update {
                        it.copy(
                            connectionsStatus = connObj?.let { c -> ApiClient.parseConnectionsStatus(c) } ?: it.connectionsStatus,
                            statusMessage = "تم حفظ إعدادات ربط MetaTrader 5 في الخادم بأمان.",
                            errorMessage = null
                        )
                    }
                    refreshDashboard()
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun testMt5Connection() {
        viewModelScope.launch {
            api.request("POST", "/api/connections/mt5/test", JSONObject())
                .onSuccess { res ->
                    val ok = res.optBoolean("ok", false)
                    val msg = res.optString("message", "")
                    loadConnectionsStatus()
                    _state.update {
                        it.copy(
                            statusMessage = if (ok) msg else null,
                            errorMessage = if (!ok) msg else null
                        )
                    }
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun saveGeminiKey(apiKey: String) {
        viewModelScope.launch {
            val body = JSONObject().put("gemini_api_key", apiKey.trim())
            api.request("PUT", "/api/connections/gemini", body)
                .onSuccess { res ->
                    val connObj = res.optJSONObject("connections")
                    _state.update {
                        it.copy(
                            connectionsStatus = connObj?.let { c -> ApiClient.parseConnectionsStatus(c) } ?: it.connectionsStatus,
                            statusMessage = "تم حفظ مفتاح GEMINI_API_KEY مشفراً في الخادم وإخفاؤه.",
                            errorMessage = null
                        )
                    }
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun testGeminiConnection() {
        viewModelScope.launch {
            api.request("POST", "/api/connections/gemini/test", JSONObject())
                .onSuccess { res ->
                    val ok = res.optBoolean("ok", false)
                    val msg = res.optString("message", "")
                    val connObj = res.optJSONObject("connections")
                    _state.update {
                        it.copy(
                            connectionsStatus = connObj?.let { c -> ApiClient.parseConnectionsStatus(c) } ?: it.connectionsStatus,
                            statusMessage = if (ok) msg else null,
                            errorMessage = if (!ok) msg else null
                        )
                    }
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    fun saveWhatsAppConnection(
        accessToken: String,
        phoneNumberId: String,
        verifyToken: String,
        appSecret: String,
        allowedNumbers: String,
        alsoTest: Boolean
    ) {
        viewModelScope.launch {
            val hasInput = listOf(accessToken, phoneNumberId, verifyToken, appSecret, allowedNumbers).any { it.isNotBlank() }
            if (hasInput) {
                val body = JSONObject()
                    .put("whatsapp_access_token", accessToken.trim())
                    .put("whatsapp_phone_number_id", phoneNumberId.trim())
                    .put("whatsapp_verify_token", verifyToken.trim())
                    .put("whatsapp_app_secret", appSecret.trim())
                    .put("whatsapp_allowed_numbers", allowedNumbers.trim())
                api.request("PUT", "/api/connections/whatsapp", body)
                    .onSuccess { res ->
                        val connObj = res.optJSONObject("connections")
                        _state.update {
                            it.copy(
                                connectionsStatus = connObj?.let { c -> ApiClient.parseConnectionsStatus(c) } ?: it.connectionsStatus,
                                statusMessage = if (!alsoTest) "تم حفظ بيانات WhatsApp Business في الخزنة المشفرة." else it.statusMessage,
                                errorMessage = null
                            )
                        }
                        refreshDashboard()
                    }
                    .onFailure { e ->
                        _state.update { it.copy(errorMessage = e.message) }
                        return@launch
                    }
            }
            if (alsoTest) {
                api.request("POST", "/api/connections/whatsapp/test", JSONObject())
                    .onSuccess { res ->
                        val ok = res.optBoolean("ok", false)
                        val msg = res.optString("message", "")
                        val connObj = res.optJSONObject("connections")
                        _state.update {
                            it.copy(
                                connectionsStatus = connObj?.let { c -> ApiClient.parseConnectionsStatus(c) } ?: it.connectionsStatus,
                                statusMessage = if (ok) msg else null,
                                errorMessage = if (!ok) msg else null
                            )
                        }
                    }
                    .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
            } else if (!hasInput) {
                _state.update { it.copy(errorMessage = "أدخل قيمة واحدة على الأقل قبل الحفظ.") }
            }
        }
    }

    fun deleteVaultSecret(secretName: String) {
        viewModelScope.launch {
            api.request("DELETE", "/api/connections/secret/$secretName")
                .onSuccess { res ->
                    val connObj = res.optJSONObject("connections")
                    _state.update {
                        it.copy(
                            connectionsStatus = connObj?.let { c -> ApiClient.parseConnectionsStatus(c) } ?: it.connectionsStatus,
                            statusMessage = "تم حذف المفتاح $secretName من الخزنة المشفرة.",
                            errorMessage = null
                        )
                    }
                    refreshDashboard()
                }
                .onFailure { e -> _state.update { it.copy(errorMessage = e.message) } }
        }
    }

    private fun parseTrades(arr: JSONArray): List<TradeDto> =
        (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            TradeDto(
                tradeId = o.getString("trade_id"),
                symbol = o.getString("symbol"),
                direction = o.getString("direction"),
                lotSize = o.getDouble("lot_size"),
                openPrice = o.getDouble("open_price"),
                closePrice = if (o.isNull("close_price")) null else o.optDouble("close_price"),
                sl = o.getDouble("sl"),
                tp = o.getDouble("tp"),
                profitUsd = o.getDouble("profit_usd"),
                commission = o.optDouble("commission", 0.0),
                swap = o.optDouble("swap", 0.0),
                status = o.getString("status"),
                isSystemTrade = o.optInt("is_system_trade", 1) == 1
            )
        }

    private fun parseSignals(arr: JSONArray): List<SignalDto> =
        (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            SignalDto(
                signalId = o.getString("signal_id"),
                symbol = o.getString("symbol"),
                timeframe = o.getString("timeframe"),
                direction = o.getString("direction"),
                status = o.getString("status"),
                entryPrice = o.getDouble("entry_price"),
                stopLoss = o.getDouble("stop_loss"),
                takeProfit = o.getDouble("take_profit"),
                riskReward = o.optDouble("risk_reward", 0.0),
                score = o.getInt("score"),
                reasonSummary = o.getString("reason_summary")
            )
        }
}
