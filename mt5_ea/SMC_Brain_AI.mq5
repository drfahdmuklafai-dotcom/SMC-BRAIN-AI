//+------------------------------------------------------------------+
//|                                                 SMC_Brain_AI.mq5 |
//|           Production MetaTrader 5 Expert Advisor Bridge          |
//|   Executes verified orders, protects manual trades, syncs state  |
//+------------------------------------------------------------------+
#property copyright "SMC BRAIN AI"
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>
#include <Trade\SymbolInfo.mqh>
#include <Trade\AccountInfo.mqh>
#include <Trade\PositionInfo.mqh>
#include <Trade\OrderInfo.mqh>
#include "Include/SMCJson.mqh"

//--- User Inputs (NEVER hardcode secrets in source code)
input string   InpBackendUrl        = "https://127.0.0.1:8000"; // Python Backend HTTPS URL
input string   InpBridgeSecret      = "";                       // MT5 Bridge Secret (configure in EA Inputs)
input ulong    InpMagicNumber       = 774209;                   // System Magic Number (protects manual trades)
input string   InpMonitoredSymbols  = "EURUSD,GBPUSD,XAUUSD";   // Monitored Symbols CSV
input ENUM_TIMEFRAMES InpLTF        = PERIOD_M15;               // Lower Timeframe (Entry)
input ENUM_TIMEFRAMES InpHTF        = PERIOD_H1;                // Higher Timeframe (Structure)
input int      InpPollIntervalSec   = 3;                        // Heartbeat & Poll Interval (sec)
input int      InpMaxSlippagePoints = 20;                       // Max Deviation in Points
input int      InpMaxSpreadPoints   = 35;                       // Max Spread Guard in Points
input int      InpBarsToSend        = 120;                      // Closed Bars to Send per Analysis

CTrade         g_trade;
CAccountInfo   g_account;
CSymbolInfo    g_symbolInfo;
CPositionInfo  g_posInfo;
COrderInfo     g_orderInfo;

string         g_processedOrderIds[];
datetime       g_lastBarTime = 0;
bool           g_wasConnected = false;
int            g_reconnectFailures = 0;

//+------------------------------------------------------------------+
//| Idempotency Cache Helpers                                        |
//+------------------------------------------------------------------+
bool IsOrderProcessed(const string orderId)
  {
   int total = ArraySize(g_processedOrderIds);
   for(int i = 0; i < total; i++)
     {
      if(g_processedOrderIds[i] == orderId)
         return true;
     }
   return false;
  }

void MarkOrderProcessed(const string orderId)
  {
   int total = ArraySize(g_processedOrderIds);
   if(total >= 500)
     {
      for(int i = 1; i < total; i++)
         g_processedOrderIds[i - 1] = g_processedOrderIds[i];
      g_processedOrderIds[total - 1] = orderId;
     }
   else
     {
      ArrayResize(g_processedOrderIds, total + 1);
      g_processedOrderIds[total] = orderId;
     }
  }

//+------------------------------------------------------------------+
//| Initialization                                                   |
//+------------------------------------------------------------------+
int OnInit()
  {
   if(StringLen(InpBridgeSecret) < 16)
     {
      Print("SMC_BRAIN_AI ERROR: Configure InpBridgeSecret (>= 16 chars) in EA Inputs.");
      return(INIT_PARAMETERS_INCORRECT);
     }

   g_trade.SetExpertMagicNumber(InpMagicNumber);
   g_trade.SetDeviationInPoints(InpMaxSlippagePoints);
   g_trade.SetAsyncMode(false); // Synchronous verified execution

   EventSetTimer(MathMax(1, InpPollIntervalSec));
   Print("SMC_BRAIN_AI initialized. MagicNumber=", InpMagicNumber);
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   Print("SMC_BRAIN_AI deinitialized. Reason=", reason);
  }

//+------------------------------------------------------------------+
//| HTTP Bridge Helper (Official MT5 WebRequest)                     |
//+------------------------------------------------------------------+
bool HttpPostJson(const string endpoint, const string bodyJson, string &responseOut, int &httpCodeOut)
  {
   char postData[];
   char resultData[];
   string resultHeaders = "";

   int len = StringToCharArray(bodyJson, postData, 0, WHOLE_ARRAY, CP_UTF8);
   if(len > 0)
      ArrayResize(postData, len - 1); // Strip trailing null byte

   string headers = "Content-Type: application/json\r\n"
                    "X-MT5-Secret: " + InpBridgeSecret + "\r\n";

   string fullUrl = InpBackendUrl + endpoint;
   ResetLastError();
   httpCodeOut = WebRequest("POST", fullUrl, headers, 5000, postData, resultData, resultHeaders);
   if(httpCodeOut < 0)
     {
      int err = GetLastError();
      Print("SMC_BRAIN_AI WebRequest failed. URL=", fullUrl, " Error=", err,
            " (Ensure URL is added in Tools -> Options -> Expert Advisors)");
      return false;
     }

   responseOut = CharArrayToString(resultData, 0, WHOLE_ARRAY, CP_UTF8);
   return (httpCodeOut >= 200 && httpCodeOut < 300);
  }

//+------------------------------------------------------------------+
//| Timer Loop: Reconnect Guard, Heartbeat, Orders, Candle Sync      |
//+------------------------------------------------------------------+
void OnTimer()
  {
   bool terminalConnected = (bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   if(!terminalConnected)
     {
      if(g_wasConnected)
         Print("SMC_BRAIN_AI WARNING: MT5 terminal lost connection to broker server. Waiting for reconnect...");
      g_wasConnected = false;
      return;
     }

   if(!g_wasConnected)
     {
      Print("SMC_BRAIN_AI INFO: MT5 terminal connected to broker server.");
      g_wasConnected = true;
      g_reconnectFailures = 0;
     }

   SendHeartbeatAndProcessOrders();
   CheckAndPushNewBarCandles();
  }

//+------------------------------------------------------------------+
//| Heartbeat, Position Sync & Order Pickup                          |
//+------------------------------------------------------------------+
void SendHeartbeatAndProcessOrders()
  {
   string symbolsArr[];
   int symCount = StringSplit(InpMonitoredSymbols, ',', symbolsArr);

   string symbolsJson = "[";
   bool firstSym = true;
   for(int i = 0; i < symCount; i++)
     {
      string sym = symbolsArr[i];
      StringTrimLeft(sym);
      StringTrimRight(sym);
      if(StringLen(sym) == 0 || !g_symbolInfo.Name(sym))
         continue;
      g_symbolInfo.RefreshRates();

      if(!firstSym) symbolsJson += ",";
      firstSym = false;
      symbolsJson += StringFormat(
         "{\"symbol\":\"%s\",\"digits\":%d,\"point\":%.8f,\"tick_size\":%.8f,\"tick_value\":%.6f,"
         "\"contract_size\":%.2f,\"volume_min\":%.4f,\"volume_max\":%.4f,\"volume_step\":%.4f,"
         "\"spread_points\":%d,\"stops_level\":%d,\"bid\":%.6f,\"ask\":%.6f}",
         JsonEscape(sym),
         g_symbolInfo.Digits(),
         g_symbolInfo.Point(),
         g_symbolInfo.TickSize(),
         g_symbolInfo.TickValue(),
         g_symbolInfo.ContractSize(),
         g_symbolInfo.LotsMin(),
         g_symbolInfo.LotsMax(),
         g_symbolInfo.LotsStep(),
         g_symbolInfo.Spread(),
         g_symbolInfo.StopsLevel(),
         g_symbolInfo.Bid(),
         g_symbolInfo.Ask()
      );
     }
   symbolsJson += "]";

   string positionsJson = "[";
   bool firstPos = true;
   int totalPositions = PositionsTotal();
   for(int i = 0; i < totalPositions; i++)
     {
      if(!g_posInfo.SelectByIndex(i))
         continue;
      if(!firstPos) positionsJson += ",";
      firstPos = false;
      string dir = (g_posInfo.PositionType() == POSITION_TYPE_BUY) ? "BUY" : "SELL";
      bool isSystem = (g_posInfo.Magic() == InpMagicNumber);
      positionsJson += StringFormat(
         "{\"ticket\":%I64u,\"symbol\":\"%s\",\"direction\":\"%s\",\"volume\":%.4f,"
         "\"open_price\":%.6f,\"sl\":%.6f,\"tp\":%.6f,\"commission\":%.2f,\"swap\":%.2f,"
         "\"profit\":%.2f,\"is_system_trade\":%s,\"opened_at\":\"%s\"}",
         g_posInfo.Ticket(),
         JsonEscape(g_posInfo.Symbol()),
         dir,
         g_posInfo.Volume(),
         g_posInfo.PriceOpen(),
         g_posInfo.StopLoss(),
         g_posInfo.TakeProfit(),
         g_posInfo.Commission(),
         g_posInfo.Swap(),
         g_posInfo.Profit(),
         isSystem ? "true" : "false",
         TimeToString(g_posInfo.Time(), TIME_DATE | TIME_SECONDS)
      );
     }
   positionsJson += "]";

   bool isDemo = (g_account.TradeMode() == ACCOUNT_TRADE_MODE_DEMO);
   string payload = StringFormat(
      "{\"account_login\":\"%I64d\",\"server_name\":\"%s\",\"broker_company\":\"%s\","
      "\"account_currency\":\"%s\",\"balance\":%.2f,\"equity\":%.2f,\"margin\":%.2f,"
      "\"free_margin\":%.2f,\"margin_level\":%.2f,\"is_demo\":%s,\"ea_version\":\"1.0.0\","
      "\"broker_time\":\"%s\",\"symbols\":%s,\"open_positions\":%s}",
      g_account.Login(),
      JsonEscape(g_account.Server()),
      JsonEscape(g_account.Company()),
      JsonEscape(g_account.Currency()),
      g_account.Balance(),
      g_account.Equity(),
      g_account.Margin(),
      g_account.FreeMargin(),
      g_account.MarginLevel(),
      isDemo ? "true" : "false",
      TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS),
      symbolsJson,
      positionsJson
   );

   string resp = "";
   int code = 0;
   if(!HttpPostJson("/api/mt5-bridge/heartbeat", payload, resp, code))
     {
      g_reconnectFailures++;
      return;
     }
   g_reconnectFailures = 0;

   // Enforce Daily Loss Halt Action: close ONLY system trades (never manual trades!)
   bool closeSystemTrades = JsonExtractBool(resp, "close_system_trades", false);
   if(closeSystemTrades)
     {
      CloseAllSystemTradesOnly();
      return;
     }

   bool haltActive = JsonExtractBool(resp, "halt_active", false);
   if(haltActive)
      return;

   ProcessPendingOrdersArray(resp);
  }

//+------------------------------------------------------------------+
//| Close ONLY System Trades (Protect Manual Trades)                 |
//+------------------------------------------------------------------+
void CloseAllSystemTradesOnly()
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      if(g_posInfo.SelectByIndex(i))
        {
         if(g_posInfo.Magic() == InpMagicNumber)
            g_trade.PositionClose(g_posInfo.Ticket(), InpMaxSlippagePoints);
        }
     }
   for(int j = OrdersTotal() - 1; j >= 0; j--)
     {
      if(g_orderInfo.SelectByIndex(j))
        {
         if(g_orderInfo.Magic() == InpMagicNumber)
            g_trade.OrderDelete(g_orderInfo.Ticket());
        }
     }
  }

//+------------------------------------------------------------------+
//| Parse & Execute Pending Orders from Backend                      |
//+------------------------------------------------------------------+
void ProcessPendingOrdersArray(const string resp)
  {
   int arrStart = StringFind(resp, "\"pending_orders\":[");
   if(arrStart < 0)
      return;
   int cursor = arrStart + StringLen("\"pending_orders\":[");
   while(cursor < StringLen(resp))
     {
      int objStart = StringFind(resp, "{", cursor);
      int arrEnd = StringFind(resp, "]", cursor);
      if(objStart < 0 || (arrEnd >= 0 && objStart > arrEnd))
         break;
      int objEnd = StringFind(resp, "}", objStart);
      if(objEnd < 0)
         break;

      string orderObj = StringSubstr(resp, objStart, objEnd - objStart + 1);
      ExecuteSingleOrderJson(orderObj);
      cursor = objEnd + 1;
     }
  }

void ExecuteSingleOrderJson(const string orderObj)
  {
   string orderId   = JsonExtractString(orderObj, "order_id");
   string symbol    = JsonExtractString(orderObj, "symbol");
   string direction = JsonExtractString(orderObj, "direction");
   double lot       = JsonExtractDouble(orderObj, "requested_lot", 0.0);
   double sl        = JsonExtractDouble(orderObj, "sl", 0.0);
   double tp        = JsonExtractDouble(orderObj, "tp", 0.0);

   if(StringLen(orderId) == 0 || IsOrderProcessed(orderId))
      return;

   MarkOrderProcessed(orderId);

   if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED))
     {
      SendExecutionReport(orderId, 10027, 0, 0, 0.0, "AutoTrading disabled in MT5 Terminal");
      return;
     }

   if(!g_symbolInfo.Name(symbol))
     {
      SendExecutionReport(orderId, 10014, 0, 0, 0.0, "Invalid symbol on broker");
      return;
     }
   g_symbolInfo.RefreshRates();

   // Spread protection
   if(g_symbolInfo.Spread() > InpMaxSpreadPoints)
     {
      SendExecutionReport(orderId, 10018, 0, 0, 0.0, "Spread exceeds InpMaxSpreadPoints");
      return;
     }

   // Volume normalization & strict validation
   double minLot = g_symbolInfo.LotsMin();
   double maxLot = g_symbolInfo.LotsMax();
   if(lot < minLot || lot > maxLot)
     {
      SendExecutionReport(orderId, 10014, 0, 0, 0.0, "Volume outside broker limits");
      return;
     }

   int digits = g_symbolInfo.Digits();
   double normSL = NormalizeDouble(sl, digits);
   double normTP = NormalizeDouble(tp, digits);
   double execPrice = (direction == "BUY") ? g_symbolInfo.Ask() : g_symbolInfo.Bid();

   // Free margin pre-check using MQL5 OrderCheck
   MqlTradeRequest req;
   MqlTradeCheckResult chk;
   ZeroMemory(req);
   ZeroMemory(chk);
   req.action   = TRADE_ACTION_DEAL;
   req.symbol   = symbol;
   req.volume   = lot;
   req.type     = (direction == "BUY") ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   req.price    = execPrice;
   req.sl       = normSL;
   req.tp       = normTP;
   req.magic    = InpMagicNumber;
   req.deviation = InpMaxSlippagePoints;

   if(!OrderCheck(req, chk))
     {
      SendExecutionReport(orderId, (int)chk.retcode, 0, 0, 0.0, "OrderCheck failed: " + chk.comment);
      return;
     }

   bool sent = false;
   if(direction == "BUY")
      sent = g_trade.Buy(lot, symbol, 0.0, normSL, normTP, orderId);
   else if(direction == "SELL")
      sent = g_trade.Sell(lot, symbol, 0.0, normSL, normTP, orderId);

   uint retcode = g_trade.ResultRetcode();
   ulong ticket = g_trade.ResultOrder();
   ulong dealId = g_trade.ResultDeal();
   double fillPrice = g_trade.ResultPrice();
   string retDesc = g_trade.ResultRetcodeDescription();

   // Official MQL5 rule: never assume OrderSend return == filled; verify retcode AND dealId!
   if(!sent || (retcode != TRADE_RETCODE_DONE && retcode != TRADE_RETCODE_DONE_PARTIAL) || dealId == 0)
     {
      SendExecutionReport(orderId, (int)retcode, ticket, dealId, fillPrice, retDesc);
      return;
     }

   SendExecutionReport(orderId, (int)retcode, ticket, dealId, fillPrice, retDesc);
  }

void SendExecutionReport(const string orderId, const int retcode, const ulong ticket,
                         const ulong dealId, const double execPrice, const string msg)
  {
   string payload = StringFormat(
      "{\"order_id\":\"%s\",\"retcode\":%d,\"ticket\":%I64u,\"deal_id\":%I64u,"
      "\"executed_price\":%.6f,\"message\":\"%s\"}",
      JsonEscape(orderId), retcode, ticket, dealId, execPrice, JsonEscape(msg)
   );
   string resp = "";
   int code = 0;
   HttpPostJson("/api/mt5-bridge/execution-report", payload, resp, code);
  }

//+------------------------------------------------------------------+
//| Push Closed OHLC Candles for Multi-Timeframe SMC Analysis        |
//+------------------------------------------------------------------+
string BuildCandlesJson(const string symbol, const ENUM_TIMEFRAMES tf, const int count)
  {
   MqlRates rates[];
   ArraySetAsSeries(rates, false);
   int copied = CopyRates(symbol, tf, 1, count, rates); // Start at shift=1 (closed bars only!)
   if(copied <= 0)
      return "[]";

   string out = "[";
   for(int i = 0; i < copied; i++)
     {
      if(i > 0) out += ",";
      out += StringFormat(
         "{\"timestamp\":\"%s\",\"open\":%.6f,\"high\":%.6f,\"low\":%.6f,\"close\":%.6f,\"volume\":%.1f}",
         TimeToString(rates[i].time, TIME_DATE | TIME_SECONDS),
         rates[i].open, rates[i].high, rates[i].low, rates[i].close, (double)rates[i].tick_volume
      );
     }
   out += "]";
   return out;
  }

string TimeframeToStr(const ENUM_TIMEFRAMES tf)
  {
   switch(tf)
     {
      case PERIOD_M5:  return "M5";
      case PERIOD_M15: return "M15";
      case PERIOD_M30: return "M30";
      case PERIOD_H1:  return "H1";
      case PERIOD_H4:  return "H4";
      case PERIOD_D1:  return "D1";
      default:         return "M15";
     }
  }

void CheckAndPushNewBarCandles()
  {
   datetime curBar = iTime(_Symbol, InpLTF, 0);
   if(curBar == 0 || curBar == g_lastBarTime)
      return;
   g_lastBarTime = curBar;

   string symbolsArr[];
   int symCount = StringSplit(InpMonitoredSymbols, ',', symbolsArr);
   for(int i = 0; i < symCount; i++)
     {
      string sym = symbolsArr[i];
      StringTrimLeft(sym);
      StringTrimRight(sym);
      if(StringLen(sym) == 0)
         continue;

      string ltfJson = BuildCandlesJson(sym, InpLTF, InpBarsToSend);
      string htfJson = BuildCandlesJson(sym, InpHTF, InpBarsToSend);
      if(ltfJson == "[]" || htfJson == "[]")
         continue;

      string payload = StringFormat(
         "{\"symbol\":\"%s\",\"ltf_timeframe\":\"%s\",\"htf_timeframe\":\"%s\","
         "\"ltf_candles\":%s,\"htf_candles\":%s}",
         JsonEscape(sym), TimeframeToStr(InpLTF), TimeframeToStr(InpHTF), ltfJson, htfJson
      );
      string resp = "";
      int code = 0;
      HttpPostJson("/api/mt5-bridge/candles", payload, resp, code);
     }
  }
//+------------------------------------------------------------------+
