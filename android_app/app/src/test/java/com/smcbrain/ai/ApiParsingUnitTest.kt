package com.smcbrain.ai

import com.smcbrain.ai.data.ApiClient
import com.smcbrain.ai.data.ScreenRoute
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ApiParsingUnitTest {
    @Test
    fun parsesSafeDefaultsFromConfig() {
        val cfg = ApiClient.parseConfig(JSONObject())
        assertEquals("MANUAL", cfg.tradingMode)
        assertFalse(cfg.liveTradingEnabled)
        assertTrue(cfg.paperTestMode)
        assertEquals("SINGLE", cfg.tradeMode)
    }

    @Test
    fun parsesConnectionsStatusAccurately() {
        val payload = JSONObject().apply {
            put("mt5", JSONObject().apply {
                put("connected", true)
                put("price_feed_active", true)
                put("fresh_symbols_count", 3)
                put("account_login", "123456")
            })
            put("gemini", JSONObject().apply {
                put("configured", false)
            })
            put("whatsapp", JSONObject().apply {
                put("configured", false)
            })
        }
        val parsed = ApiClient.parseConnectionsStatus(payload)
        assertTrue(parsed.mt5.connected)
        assertTrue(parsed.mt5.priceFeedActive)
        assertEquals(3, parsed.mt5.freshSymbolsCount)
        assertEquals("123456", parsed.mt5.accountLogin)
        assertFalse(parsed.gemini.configured)
        assertFalse(parsed.whatsapp.configured)
    }

    @Test
    fun parsesMonitoredPairs() {
        val payload = JSONObject().put("monitored_pairs", JSONArray(listOf("EURUSD", "XAUUSD")))
        val cfg = ApiClient.parseConfig(payload)
        assertEquals(listOf("EURUSD", "XAUUSD"), cfg.monitoredPairs)
    }

    @Test
    fun screenRoutesContainArabicTitles() {
        assertEquals(17, ScreenRoute.entries.size)
        assertTrue(ScreenRoute.entries.all { it.titleAr.isNotBlank() })
    }
}
