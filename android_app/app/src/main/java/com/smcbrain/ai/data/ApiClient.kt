package com.smcbrain.ai.data

import android.content.Context
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.smcbrain.ai.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class ApiClient(context: Context) {
    private val masterKey = MasterKey.Builder(context)
        .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
        .build()

    private val prefs = EncryptedSharedPreferences.create(
        context,
        "smc_brain_secure_prefs",
        masterKey,
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
    )

    private val client = OkHttpClient.Builder()
        .connectTimeout(12, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .build()

    private val jsonMedia = "application/json; charset=utf-8".toMediaType()

    @Volatile
    private var sessionToken: String? = null

    fun getServerUrl(): String =
        prefs.getString("server_url", BuildConfig.DEFAULT_BASE_URL)
            ?.takeIf { it.isNotBlank() }
            ?: BuildConfig.DEFAULT_BASE_URL

    fun setServerUrl(url: String): String {
        val cleaned = url.trim().trimEnd('/')
        require(cleaned.startsWith("https://", ignoreCase = true) && cleaned.length > 8) {
            "يجب أن يبدأ رابط الخادم بـ https:// لحماية البيانات."
        }
        val normalized = "https://" + cleaned.substring(8)
        prefs.edit().putString("server_url", normalized).apply()
        return normalized
    }

    fun setSessionToken(token: String?) {
        sessionToken = token
    }

    fun hasSession(): Boolean = !sessionToken.isNullOrBlank()

    suspend fun request(
        method: String,
        path: String,
        body: JSONObject? = null
    ): Result<JSONObject> = withContext(Dispatchers.IO) {
        runCatching {
            val baseUrl = getServerUrl().trimEnd('/')
            require(baseUrl.startsWith("https://", ignoreCase = true)) {
                "الاتصال غير المشفر غير مسموح به. استخدم https:// فقط."
            }
            val reqBuilder = Request.Builder().url("$baseUrl$path")
            sessionToken?.let { reqBuilder.addHeader("Authorization", "Bearer $it") }

            when (method) {
                "GET" -> reqBuilder.get()
                "POST" -> reqBuilder.post((body?.toString() ?: "{}").toRequestBody(jsonMedia))
                "PUT" -> reqBuilder.put((body?.toString() ?: "{}").toRequestBody(jsonMedia))
                "DELETE" -> reqBuilder.delete()
                else -> error("Unsupported HTTP method: $method")
            }

            client.newCall(reqBuilder.build()).execute().use { resp ->
                val text = resp.body?.string().orEmpty().trim()
                val parsed = if (text.isNotEmpty()) runCatching { JSONObject(text) }.getOrNull() else JSONObject()
                if (!resp.isSuccessful) {
                    val errMsg = parsed?.optString("error")?.takeIf { it.isNotBlank() }
                        ?: "خطأ من الخادم (HTTP ${resp.code})"
                    error(errMsg)
                }
                parsed ?: error("استجابة غير صالحة من الخادم (HTTP ${resp.code})")
            }
        }
    }

    companion object {
        private fun parseSecretStatus(obj: JSONObject?): VaultSecretStatusDto {
            if (obj == null) return VaultSecretStatusDto()
            return VaultSecretStatusDto(
                configured = obj.optBoolean("configured", false),
                source = obj.optString("source", "none"),
                masked = obj.optString("masked", ""),
                updatedAt = obj.optString("updated_at", "")
            )
        }

        private fun parseLastTest(obj: JSONObject?): ConnectionTestDto? {
            if (obj == null) return null
            return ConnectionTestDto(
                ok = obj.optBoolean("ok", false),
                message = obj.optString("message", ""),
                testedAt = obj.optString("tested_at", "")
            )
        }

        fun parseConnectionsStatus(obj: JSONObject): ConnectionsStatusDto {
            val mt5 = obj.optJSONObject("mt5") ?: JSONObject()
            val gemini = obj.optJSONObject("gemini") ?: JSONObject()
            val wa = obj.optJSONObject("whatsapp") ?: JSONObject()
            return ConnectionsStatusDto(
                mt5 = Mt5ConnectionDto(
                    connected = mt5.optBoolean("connected", false),
                    priceFeedActive = mt5.optBoolean("price_feed_active", false),
                    freshSymbolsCount = mt5.optInt("fresh_symbols_count", 0),
                    totalSymbolsCount = mt5.optInt("total_symbols_count", 0),
                    latestPriceAt = mt5.optString("latest_price_at", ""),
                    backendUrl = mt5.optString("backend_url", ""),
                    accountLogin = mt5.optString("account_login", ""),
                    serverName = mt5.optString("server_name", ""),
                    lastHeartbeatAt = mt5.optString("last_heartbeat_at", ""),
                    secretStatus = parseSecretStatus(mt5.optJSONObject("secret_status"))
                ),
                gemini = GeminiConnectionDto(
                    model = gemini.optString("model", "gemini-4-hydrogen"),
                    configured = gemini.optBoolean("configured", false),
                    secretStatus = parseSecretStatus(gemini.optJSONObject("secret_status")),
                    lastTest = parseLastTest(gemini.optJSONObject("last_test"))
                ),
                whatsapp = WhatsAppConnectionDto(
                    configured = wa.optBoolean("configured", false),
                    accessToken = parseSecretStatus(wa.optJSONObject("access_token")),
                    phoneNumberId = parseSecretStatus(wa.optJSONObject("phone_number_id")),
                    verifyToken = parseSecretStatus(wa.optJSONObject("verify_token")),
                    appSecret = parseSecretStatus(wa.optJSONObject("app_secret")),
                    allowedNumbers = parseSecretStatus(wa.optJSONObject("allowed_numbers")),
                    lastTest = parseLastTest(wa.optJSONObject("last_test"))
                )
            )
        }

        fun parseConfig(obj: JSONObject): SystemConfigDto {
            val pairsArr = obj.optJSONArray("monitored_pairs") ?: JSONArray()
            val pairs = (0 until pairsArr.length()).map { pairsArr.getString(it) }
            return SystemConfigDto(
                tradingMode = obj.optString("trading_mode", "MANUAL"),
                liveTradingEnabled = obj.optBoolean("live_trading_enabled", false),
                paperTestMode = obj.optBoolean("paper_test_mode", true),
                tradeMode = obj.optString("trade_mode", "SINGLE"),
                maxOpenTrades = obj.optInt("max_open_trades", 1),
                monitoredPairs = pairs,
                riskPreset = obj.optString("risk_preset", "5"),
                riskAmountUsd = obj.optDouble("risk_amount_usd", 5.0),
                multipliersEnabled = obj.optBoolean("multipliers_enabled", false),
                multiplierFactor = obj.optDouble("multiplier_factor", 2.0),
                maxMultiplierSteps = obj.optInt("max_multiplier_steps", 3),
                maxTradeAmountUsd = obj.optDouble("max_trade_amount_usd", 25.0),
                maxConsecutiveLosses = obj.optInt("max_consecutive_losses", 3),
                maxTotalExposureUsd = obj.optDouble("max_total_exposure_usd", 50.0),
                dailyLossLimitUsd = obj.optDouble("daily_loss_limit_usd", 20.0),
                dailyLossAction = obj.optString("daily_loss_action", "HALT_NEW_ONLY"),
                minSignalScore = obj.optInt("min_signal_score", 65),
                maxSpreadPoints = obj.optInt("max_spread_points", 35),
                whatsappNotificationsEnabled = obj.optBoolean("whatsapp_notifications_enabled", true)
            )
        }
    }
}
