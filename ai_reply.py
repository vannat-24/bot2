import logging
import os
import aiohttp

from config import ADMIN_CONTACT, BOT_NAME, PLANS, format_price
from database import get_setting

logger = logging.getLogger(__name__)


async def generate_ai_reply(user_text: str, user_name: str = "") -> str | None:
    ai_enabled = await get_setting("ai_enabled", "1")
    if ai_enabled != "1":
        return None

    api_key = (await get_setting("gemini_api_key", "")).strip() or os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    custom_prompt = (await get_setting("ai_system_prompt", "")).strip()
    plans_desc = ", ".join(
        f"{k}: {v['label']} ({format_price(v['price'])})"
        for k, v in PLANS.items()
    )
    system_instruction = custom_prompt or (
        f"អ្នកគឺជាជំនួយការឆ្លើយតបអតិថិជនជាភាសាខ្មែរ សម្រាប់ {BOT_NAME}។ "
        f"គម្រោង VIP មាន៖ {plans_desc}។ "
        f"ទំនាក់ទំនង Admin៖ {ADMIN_CONTACT}។ "
        "ឆ្លើយតបឱ្យខ្លី ច្បាស់ រួសរាយ និងណែនាំឱ្យចុច «💳 បង់ប្រាក់» ដើម្បីទទួល QR Code និងផ្ញើវិក្កយបត្រ។"
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [
            {
                "role": "user",
                "parts": [{"text": f"User ({user_name or 'Customer'}): {user_text}"}],
            }
        ],
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 400},
    }

    try:
        timeout = aiohttp.ClientTimeout(total=12)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload) as resp:
                if resp.status != 200:
                    logger.warning("Gemini API error status=%s", resp.status)
                    return None
                data = await resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    return None
                parts = candidates[0].get("content", {}).get("parts") or []
                reply = "".join(p.get("text", "") for p in parts).strip()
                return reply or None
    except Exception as e:
        logger.warning("Gemini AI reply failed: %s", e)
        return None
