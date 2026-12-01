package com.smcbrain.ai.data

enum class ScreenRoute(val titleAr: String) {
    DASHBOARD("لوحة التحكم"),
    MARKET_ANALYSIS("تحليل السوق"),
    MANUAL_TRADING("التداول اليدوي"),
    AUTOMATIC_TRADING("التداول الآلي"),
    SIGNAL_APPROVAL("اعتماد الإشارات"),
    OPEN_POSITIONS("الصفقات المفتوحة"),
    TRADE_HISTORY("سجل الصفقات"),
    MONEY_MANAGEMENT("إدارة رأس المال"),
    RISK_MANAGEMENT("إدارة المخاطر"),
    MULTIPLIERS_SETTINGS("إعدادات المضاعفات"),
    DAILY_LOSS_PROTECTION("الحماية اليومية"),
    WHATSAPP_SETTINGS("إعدادات واتساب"),
    AI_LEARNING("التعلم الذكي"),
    REPORTS("التقارير"),
    MT5_CONNECTION("اتصال MT5"),
    CONNECTIONS_SETTINGS("إعدادات الربط"),
    SECURITY_SETTINGS("إعدادات الأمان")
}

data class VaultSecretStatusDto(
    val configured: Boolean = false,
    val source: String = "none",
    val masked: String = "",
    val updatedAt: String = ""
)

data class ConnectionTestDto(
    val ok: Boolean = false,
    val message: String = "",
    val testedAt: String = ""
)

data class Mt5ConnectionDto(
    val connected: Boolean = false,
    val priceFeedActive: Boolean = false,
    val freshSymbolsCount: Int = 0,
    val totalSymbolsCount: Int = 0,
    val latestPriceAt: String = "",
    val backendUrl: String = "",
    val accountLogin: String = "",
    val serverName: String = "",
    val lastHeartbeatAt: String = "",
    val secretStatus: VaultSecretStatusDto = VaultSecretStatusDto()
)

data class GeminiConnectionDto(
    val model: String = "gemini-4-hydrogen",
    val configured: Boolean = false,
    val secretStatus: VaultSecretStatusDto = VaultSecretStatusDto(),
    val lastTest: ConnectionTestDto? = null
)

data class WhatsAppConnectionDto(
    val configured: Boolean = false,
    val accessToken: VaultSecretStatusDto = VaultSecretStatusDto(),
    val phoneNumberId: VaultSecretStatusDto = VaultSecretStatusDto(),
    val verifyToken: VaultSecretStatusDto = VaultSecretStatusDto(),
    val appSecret: VaultSecretStatusDto = VaultSecretStatusDto(),
    val allowedNumbers: VaultSecretStatusDto = VaultSecretStatusDto(),
    val lastTest: ConnectionTestDto? = null
)

data class ConnectionsStatusDto(
    val mt5: Mt5ConnectionDto = Mt5ConnectionDto(),
    val gemini: GeminiConnectionDto = GeminiConnectionDto(),
    val whatsapp: WhatsAppConnectionDto = WhatsAppConnectionDto()
)

data class SystemConfigDto(
    val tradingMode: String = "MANUAL",
    val liveTradingEnabled: Boolean = false,
    val paperTestMode: Boolean = true,
    val tradeMode: String = "SINGLE",
    val maxOpenTrades: Int = 1,
    val monitoredPairs: List<String> = listOf("EURUSD", "GBPUSD", "XAUUSD"),
    val riskPreset: String = "5",
    val riskAmountUsd: Double = 5.0,
    val multipliersEnabled: Boolean = false,
    val multiplierFactor: Double = 2.0,
    val maxMultiplierSteps: Int = 3,
    val maxTradeAmountUsd: Double = 25.0,
    val maxConsecutiveLosses: Int = 3,
    val maxTotalExposureUsd: Double = 50.0,
    val dailyLossLimitUsd: Double = 20.0,
    val dailyLossAction: String = "HALT_NEW_ONLY",
    val minSignalScore: Int = 65,
    val maxSpreadPoints: Int = 35,
    val whatsappNotificationsEnabled: Boolean = true
)

data class DailyProtectionDto(
    val isHalted: Boolean = false,
    val haltReason: String = "",
    val realizedPnlToday: Double = 0.0,
    val floatingPnl: Double = 0.0,
    val commissionToday: Double = 0.0,
    val swapToday: Double = 0.0,
    val totalDailyLoss: Double = 0.0,
    val consecutiveLosses: Int = 0,
    val currentMultiplierStep: Int = 0,
    val resetRequired: Boolean = false
)

data class Mt5BridgeDto(
    val connected: Boolean = false,
    val accountLogin: String = "",
    val serverName: String = "",
    val brokerCompany: String = "",
    val accountCurrency: String = "USD",
    val balance: Double = 0.0,
    val equity: Double = 0.0,
    val freeMargin: Double = 0.0,
    val marginLevel: Double = 0.0,
    val isDemo: Boolean = true,
    val lastHeartbeatAt: String = ""
)

data class SignalDto(
    val signalId: String,
    val symbol: String,
    val timeframe: String,
    val direction: String,
    val status: String,
    val entryPrice: Double,
    val stopLoss: Double,
    val takeProfit: Double,
    val riskReward: Double,
    val score: Int,
    val reasonSummary: String
)

data class TradeDto(
    val tradeId: String,
    val symbol: String,
    val direction: String,
    val lotSize: Double,
    val openPrice: Double,
    val closePrice: Double?,
    val sl: Double,
    val tp: Double,
    val profitUsd: Double,
    val commission: Double,
    val swap: Double,
    val status: String,
    val isSystemTrade: Boolean
)

data class LearningReportDto(
    val totalClosedTrades: Int = 0,
    val wins: Int = 0,
    val losses: Int = 0,
    val winRate: Double = 0.0,
    val profitFactor: Double = 0.0,
    val netProfitUsd: Double = 0.0,
    val dataSufficient: Boolean = false,
    val recommendations: List<String> = emptyList()
)

data class AuditLogDto(
    val id: Long,
    val actor: String,
    val action: String,
    val resource: String,
    val severity: String,
    val createdAt: String
)
