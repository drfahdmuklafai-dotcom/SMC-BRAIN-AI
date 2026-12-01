"""
Server-side Gemini AI Integration Service for SMC BRAIN AI.
- Reads GEMINI_API_KEY exclusively from SecretVault / server environment.
- Uses active model 'gemini-4-hydrogen'.
- Strictly advisory: helps interpret SMC market structure; NEVER alters risk, lot sizes, multipliers, or daily loss limits.
- Never echoes or logs the API key in responses or error messages.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from backend.vault import SecretVault

GEMINI_MODEL = "gemini-4-hydrogen"
GEMINI_ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"


class GeminiService:
    def __init__(self, vault: SecretVault) -> None:
        self.vault = vault

    def _get_api_key(self) -> str:
        key = self.vault.get_secret("GEMINI_API_KEY")
        if key in ("", "MY_GEMINI_API_KEY"):
            return ""
        return key

    def is_configured(self) -> bool:
        return bool(self._get_api_key())

    def _call_gemini(self, contents: str, system_instruction: str) -> tuple[bool, str]:
        api_key = self._get_api_key()
        if not api_key:
            return False, "مفتاح GEMINI_API_KEY غير مضبوط على الخادم."

        payload = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": contents}]}],
        }
        req = urllib.request.Request(
            GEMINI_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
                "User-Agent": "aistudio-build",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                candidates = data.get("candidates") or []
                if not candidates:
                    return False, "لم يُعد نموذج Gemini أي نص."
                parts = candidates[0].get("content", {}).get("parts") or []
                text = "".join(str(p.get("text", "")) for p in parts).strip()
                return True, text or "تم الاتصال بنجاح."
        except urllib.error.HTTPError as exc:
            code = exc.code
            raw_err = exc.read().decode("utf-8", errors="replace")
            # Strip any accidental key echo before returning
            safe_err = raw_err.replace(api_key, "***")
            if code in (400, 401, 403):
                return False, f"رفضت خدمة Gemini المفتاح أو الصلاحية (HTTP {code}). تحقق من صلاحية المفتاح."
            if code == 429:
                return False, "تم تجاوز حد الطلبات (HTTP 429) لحساب Gemini الحالي."
            return False, f"خطأ من خدمة Gemini (HTTP {code}): {safe_err[:180]}"
        except Exception as exc:
            safe_msg = str(exc).replace(api_key, "***")
            return False, f"تعذر الاتصال بخدمة Gemini: {safe_msg}"

    def test_connection(self) -> dict[str, Any]:
        ok, message = self._call_gemini(
            contents="أجب بكلمة واحدة فقط: متصل.",
            system_instruction="أجب باختصار شديد.",
        )
        return {
            "ok": ok,
            "connected": ok,
            "model": GEMINI_MODEL,
            "message": message if not ok else f"متصل بنجاح بنموذج {GEMINI_MODEL}",
        }

    def explain_smc_analysis(self, symbol: str, analysis: dict[str, Any], signal: dict[str, Any] | None) -> dict[str, Any]:
        system_instruction = (
            "أنت محلل مساعد داخل نظام SMC BRAIN AI تشرح بنية السوق وفق Smart Money Concepts باللغة العربية بوضوح. "
            "قواعد صارمة: لا تصف أي صفقة بأنها مضمونة الربح، ولا تقترح أو تعدّل حجم اللوت أو المخاطرة أو المضاعفات أو حد الخسارة اليومية."
        )
        summary_prompt = (
            f"اشرح بإيجاز المعطيات الهيكلية التالية للزوج {symbol}:\n"
            f"{json.dumps({'analysis': analysis, 'signal': signal}, ensure_ascii=False)[:4000]}"
        )
        ok, explanation = self._call_gemini(summary_prompt, system_instruction)
        return {"ok": ok, "model": GEMINI_MODEL, "explanation": explanation}
