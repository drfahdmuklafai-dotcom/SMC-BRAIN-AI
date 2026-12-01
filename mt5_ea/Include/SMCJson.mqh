//+------------------------------------------------------------------+
//|                                                      SMCJson.mqh |
//|                     Minimal Safe JSON Builder & Parser for MQL5  |
//+------------------------------------------------------------------+
#property copyright "SMC BRAIN AI"
#property strict

string JsonEscape(const string text)
  {
   string out = text;
   StringReplace(out, "\\", "\\\\");
   StringReplace(out, "\"", "\\\"");
   StringReplace(out, "\n", "\\n");
   StringReplace(out, "\r", "\\r");
   return out;
  }

string JsonExtractString(const string json, const string key)
  {
   string pattern = "\"" + key + "\":";
   int pos = StringFind(json, pattern);
   if(pos < 0)
      return "";
   int start = pos + StringLen(pattern);
   while(start < StringLen(json) && (StringGetCharacter(json, start) == ' ' || StringGetCharacter(json, start) == '\t'))
      start++;
   if(start >= StringLen(json) || StringGetCharacter(json, start) != '"')
      return "";
   start++;
   int end = start;
   while(end < StringLen(json))
     {
      ushort ch = StringGetCharacter(json, end);
      if(ch == '"' && StringGetCharacter(json, end - 1) != '\\')
         break;
      end++;
     }
   return StringSubstr(json, start, end - start);
  }

double JsonExtractDouble(const string json, const string key, const double fallback = 0.0)
  {
   string pattern = "\"" + key + "\":";
   int pos = StringFind(json, pattern);
   if(pos < 0)
      return fallback;
   int start = pos + StringLen(pattern);
   while(start < StringLen(json) && StringGetCharacter(json, start) == ' ')
      start++;
   int end = start;
   while(end < StringLen(json))
     {
      ushort ch = StringGetCharacter(json, end);
      if(ch == ',' || ch == '}' || ch == ']' || ch == ' ')
         break;
      end++;
     }
   string raw = StringSubstr(json, start, end - start);
   if(StringLen(raw) == 0)
      return fallback;
   return StringToDouble(raw);
  }

bool JsonExtractBool(const string json, const string key, const bool fallback = false)
  {
   string pattern = "\"" + key + "\":";
   int pos = StringFind(json, pattern);
   if(pos < 0)
      return fallback;
   int start = pos + StringLen(pattern);
   while(start < StringLen(json) && StringGetCharacter(json, start) == ' ')
      start++;
   if(StringSubstr(json, start, 4) == "true")
      return true;
   if(StringSubstr(json, start, 5) == "false")
      return false;
   return fallback;
  }
//+------------------------------------------------------------------+
