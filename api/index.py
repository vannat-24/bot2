import sys
from pathlib import Path

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Query, Request

from config import BOT_TOKEN, CRON_SECRET, WEBHOOK_SECRET
from database import init_db
from fsm_storage import DatabaseStorage
from handlers import admin, user
from scheduler import run_expired_check, run_reminders_check

app = FastAPI(title="Telegram Story Bot Webhook")
_db_initialized = False


async def _ensure_db() -> None:
    global _db_initialized
    if not _db_initialized:
        await init_db()
        _db_initialized = True


def _build_bot_dp() -> tuple[Bot, Dispatcher]:
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        raise HTTPException(status_code=500, detail="BOT_TOKEN is not configured")
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=DatabaseStorage())
    dp.include_router(admin.router)
    dp.include_router(user.router)
    return bot, dp


@app.get("/")
@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    if WEBHOOK_SECRET and x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    await _ensure_db()
    payload = await request.json()
    update = Update.model_validate(payload)

    bot, dp = _build_bot_dp()
    try:
        await dp.feed_update(bot, update)
    finally:
        await bot.session.close()
    return {"ok": True}


@app.api_route("/api/cron", methods=["GET", "POST"])
async def cron_job(
    authorization: str | None = Header(default=None),
    secret: str | None = Query(default=None),
) -> dict[str, int | bool]:
    if CRON_SECRET:
        bearer_ok = authorization == f"Bearer {CRON_SECRET}"
        query_ok = secret == CRON_SECRET
        if not (bearer_ok or query_ok):
            raise HTTPException(status_code=403, detail="Invalid cron secret")

    await _ensure_db()
    bot, _ = _build_bot_dp()
    try:
        expired_count = await run_expired_check(bot)
        reminded_count = await run_reminders_check(bot)
    finally:
        await bot.session.close()

    return {
        "ok": True,
        "expired_kicked": expired_count,
        "reminders_sent": reminded_count,
    }


@app.get("/api/set-webhook")
async def register_webhook(
    request: Request,
    secret: str | None = Query(default=None),
) -> dict[str, str | bool]:
    if CRON_SECRET and secret != CRON_SECRET:
        raise HTTPException(status_code=403, detail="Invalid secret")

    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    proto = request.headers.get("x-forwarded-proto", "https")
    webhook_url = f"{proto}://{host}/api/webhook"

    bot, _ = _build_bot_dp()
    try:
        await bot.set_webhook(
            url=webhook_url,
            secret_token=WEBHOOK_SECRET or None,
            drop_pending_updates=True,
        )
    finally:
        await bot.session.close()

    return {"ok": True, "webhook_url": webhook_url}
