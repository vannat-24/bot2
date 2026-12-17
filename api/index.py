import hmac
import html
import logging
import os
import sys
from pathlib import Path
from urllib.parse import quote

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from config import (
    ABA_INFO,
    ACLEDA_INFO,
    ACLEDA_LINK,
    ADMIN_CONTACT,
    BOT_TOKEN,
    BOT_USERNAME,
    CRON_SECRET,
    DATABASE_URL,
    PLANS,
    SUPER_ADMIN_IDS,
    WEBHOOK_SECRET,
    WING_INFO,
)
from database import (
    acquire_cron_lock,
    add_auto_reply,
    add_story,
    claim_update,
    delete_auto_reply,
    get_all_stories,
    get_setting,
    get_stats,
    get_user_message,
    init_db,
    list_auto_replies,
    list_recent_messages,
    mark_message_replied,
    mark_update_completed,
    record_error_log,
    release_cron_lock,
    release_update_on_failure,
    set_setting,
)
from fsm_storage import DatabaseStorage
from handlers import admin, user
from scheduler import process_removal_queue, run_expired_check, run_reminders_check

logger = logging.getLogger(__name__)
app = FastAPI(title="Khmer Movie Telegram Bot API")
_db_initialized = False

dp = Dispatcher(storage=DatabaseStorage())
dp.include_router(admin.router)
dp.include_router(user.router)


class AutoReplyIn(BaseModel):
    keyword: str
    reply_text: str


class ReplyMessageIn(BaseModel):
    reply_text: str


class StoryIn(BaseModel):
    title: str
    description: str = ""


class SettingsIn(BaseModel):
    bot_token: str | None = None
    bot_username: str | None = None
    gemini_api_key: str | None = None
    ai_enabled: str | None = None
    ai_system_prompt: str | None = None


async def _ensure_db() -> None:
    global _db_initialized
    if not _db_initialized:
        if not SUPER_ADMIN_IDS:
            raise HTTPException(
                status_code=500, detail="SUPER_ADMIN_IDS is not configured"
            )
        if os.getenv("VERCEL") == "1" and not DATABASE_URL:
            raise HTTPException(
                status_code=500,
                detail="DATABASE_URL is required for persistent Vercel storage",
            )
        await init_db()
        _db_initialized = True


def _secrets_match(provided: str | None, expected: str) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided, expected)


def _require_admin_secret(x_admin_secret: str | None) -> None:
    if os.getenv("VERCEL") == "1" and not CRON_SECRET:
        raise HTTPException(status_code=500, detail="CRON_SECRET is not configured")
    if CRON_SECRET and not _secrets_match(x_admin_secret, CRON_SECRET):
        raise HTTPException(status_code=403, detail="Invalid admin secret")


async def _build_bot() -> Bot:
    token = (await get_setting("bot_token", "")).strip() or BOT_TOKEN
    if not token or token == "YOUR_BOT_TOKEN_HERE":
        raise HTTPException(status_code=500, detail="BOT_TOKEN is not configured")
    return Bot(token=token)


@app.get("/api/admin/replies")
async def api_list_replies(x_admin_secret: str | None = Header(default=None)) -> dict:
    _require_admin_secret(x_admin_secret)
    await _ensure_db()
    return {"items": await list_auto_replies()}


@app.post("/api/admin/replies")
async def api_add_reply(
    payload: AutoReplyIn,
    x_admin_secret: str | None = Header(default=None),
) -> dict:
    _require_admin_secret(x_admin_secret)
    await _ensure_db()
    rule_id = await add_auto_reply(payload.keyword, payload.reply_text)
    return {"ok": True, "id": rule_id}


@app.delete("/api/admin/replies/{rule_id}")
async def api_delete_reply(
    rule_id: int,
    x_admin_secret: str | None = Header(default=None),
) -> dict:
    _require_admin_secret(x_admin_secret)
    await _ensure_db()
    ok = await delete_auto_reply(rule_id)
    return {"ok": ok}


@app.get("/api/admin/messages")
async def api_list_messages(x_admin_secret: str | None = Header(default=None)) -> dict:
    _require_admin_secret(x_admin_secret)
    await _ensure_db()
    return {"items": await list_recent_messages(limit=30)}


@app.post("/api/admin/messages/{msg_id}/reply")
async def api_reply_message(
    msg_id: int,
    payload: ReplyMessageIn,
    x_admin_secret: str | None = Header(default=None),
) -> dict:
    _require_admin_secret(x_admin_secret)
    await _ensure_db()
    record = await get_user_message(msg_id)
    if not record:
        raise HTTPException(status_code=404, detail="Message not found")

    bot = await _build_bot()
    try:
        await bot.send_message(
            chat_id=record["user_id"],
            text=f"💬 <b>ការឆ្លើយតបពី Admin៖</b>\n\n{payload.reply_text}",
            parse_mode="HTML",
        )
    finally:
        await bot.session.close()

    await mark_message_replied(msg_id, payload.reply_text)
    return {"ok": True}


@app.post("/api/admin/stories")
async def api_add_story(
    payload: StoryIn,
    x_admin_secret: str | None = Header(default=None),
) -> dict:
    _require_admin_secret(x_admin_secret)
    await _ensure_db()
    story_id = await add_story(payload.title, payload.description)
    return {"ok": True, "id": story_id}


def _mask_secret(val: str) -> str:
    if len(val) <= 6:
        return "••••"
    return "••••" + val[-4:]


@app.get("/api/admin/settings")
async def api_get_settings(x_admin_secret: str | None = Header(default=None)) -> dict:
    _require_admin_secret(x_admin_secret)
    await _ensure_db()
    bot_token = (await get_setting("bot_token", "")).strip() or BOT_TOKEN
    gemini_key = (await get_setting("gemini_api_key", "")).strip()
    return {
        "bot_token_configured": bool(bot_token),
        "bot_token_masked": _mask_secret(bot_token) if bot_token else "",
        "bot_username": (await get_setting("bot_username", "")).strip() or BOT_USERNAME,
        "gemini_configured": bool(gemini_key),
        "gemini_masked": _mask_secret(gemini_key) if gemini_key else "",
        "ai_enabled": await get_setting("ai_enabled", "1"),
        "ai_system_prompt": await get_setting("ai_system_prompt", ""),
    }


@app.post("/api/admin/settings")
async def api_save_settings(
    payload: SettingsIn,
    x_admin_secret: str | None = Header(default=None),
) -> dict:
    _require_admin_secret(x_admin_secret)
    await _ensure_db()
    if payload.bot_token:
        await set_setting("bot_token", payload.bot_token.strip())
    if payload.bot_username is not None:
        await set_setting("bot_username", payload.bot_username.strip().lstrip("@"))
    if payload.gemini_api_key:
        await set_setting("gemini_api_key", payload.gemini_api_key.strip())
    if payload.ai_enabled in ("0", "1"):
        await set_setting("ai_enabled", payload.ai_enabled)
    if payload.ai_system_prompt is not None:
        await set_setting("ai_system_prompt", payload.ai_system_prompt.strip())
    return {"ok": True}


@app.post("/api/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    if os.getenv("VERCEL") == "1" and not WEBHOOK_SECRET:
        raise HTTPException(status_code=500, detail="WEBHOOK_SECRET is not configured")
    if WEBHOOK_SECRET and not _secrets_match(x_telegram_bot_api_secret_token, WEBHOOK_SECRET):
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    await _ensure_db()
    payload = await request.json()
    update = Update.model_validate(payload)

    if not await claim_update(update.update_id):
        return {"ok": True, "duplicate": True}

    bot = await _build_bot()
    try:
        await dp.feed_update(bot, update)
        await mark_update_completed(update.update_id)
    except Exception as exc:
        await release_update_on_failure(update.update_id)
        logger.exception("Webhook processing failed for update_id=%s", update.update_id)
        try:
            await record_error_log("webhook", type(exc).__name__, str(exc))
        except Exception:
            pass
        raise
    finally:
        await bot.session.close()
    return {"ok": True}


@app.api_route("/api/cron", methods=["GET", "POST"])
async def cron_job(
    authorization: str | None = Header(default=None),
    secret: str | None = Query(default=None),
) -> dict[str, int | bool | str]:
    if os.getenv("VERCEL") == "1" and not CRON_SECRET:
        raise HTTPException(status_code=500, detail="CRON_SECRET is not configured")
    if CRON_SECRET:
        bearer_ok = _secrets_match(authorization, f"Bearer {CRON_SECRET}")
        query_ok = _secrets_match(secret, CRON_SECRET)
        if not (bearer_ok or query_ok):
            raise HTTPException(status_code=403, detail="Invalid cron secret")

    await _ensure_db()
    if not await acquire_cron_lock("daily_cron", ttl_seconds=300):
        return {"ok": True, "skipped": "locked"}

    bot = await _build_bot()
    try:
        expired_count = await run_expired_check(bot)
        removed_count, removal_failed = await process_removal_queue(bot)
        reminded_count = await run_reminders_check(bot)
    except Exception as exc:
        logger.exception("Cron job failed")
        try:
            await record_error_log("cron", type(exc).__name__, str(exc))
        except Exception:
            pass
        raise
    finally:
        await release_cron_lock("daily_cron")
        await bot.session.close()

    return {
        "ok": True,
        "expired_revoked": expired_count,
        "channel_removed": removed_count,
        "channel_removal_failed": removal_failed,
        "reminders_sent": reminded_count,
    }


@app.get("/api/set-webhook")
async def register_webhook(
    request: Request,
    secret: str | None = Query(default=None),
) -> dict[str, str | bool]:
    if os.getenv("VERCEL") == "1" and not CRON_SECRET:
        raise HTTPException(status_code=500, detail="CRON_SECRET is not configured")
    if CRON_SECRET and not _secrets_match(secret, CRON_SECRET):
        raise HTTPException(status_code=403, detail="Invalid secret")

    await _ensure_db()
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    proto = request.headers.get("x-forwarded-proto", "https")
    webhook_url = f"{proto}://{host}/api/webhook"

    bot = await _build_bot()
    try:
        await bot.set_webhook(
            url=webhook_url,
            secret_token=WEBHOOK_SECRET or None,
            drop_pending_updates=True,
        )
    finally:
        await bot.session.close()

    return {"ok": True, "webhook_url": webhook_url}
