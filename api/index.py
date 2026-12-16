import html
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

from config import (
    ABA_INFO,
    ACLEDA_INFO,
    ACLEDA_LINK,
    ADMIN_CONTACT,
    BOT_TOKEN,
    BOT_USERNAME,
    CRON_SECRET,
    PLANS,
    WEBHOOK_SECRET,
    WING_INFO,
)
from database import get_all_stories, init_db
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


@app.get("/", response_class=HTMLResponse)
@app.get("/webview", response_class=HTMLResponse)
async def web_view() -> HTMLResponse:
    stories = []
    try:
        await _ensure_db()
        stories = await get_all_stories()
    except Exception:
        stories = []

    plans_html = "".join(
        f"""
        <div class="card plan">
          <div class="plan-title">{html.escape(str(info['label']))}</div>
          <div class="plan-price">${html.escape(str(info['price']))}</div>
          <div class="plan-code">Code: {html.escape(code)}</div>
        </div>
        """
        for code, info in PLANS.items()
    )

    if stories:
        stories_html = "".join(
            f"""
            <div class="story-item">
              <div class="story-title">🎬 {html.escape(str(s.get('title', '')))}</div>
              <div class="story-desc">{html.escape(str(s.get('description', '') or 'រឿង VIP ក្នុង Private Channel'))}</div>
            </div>
            """
            for s in stories[:20]
        )
    else:
        stories_html = '<div class="muted">មិនទាន់មានបញ្ជីរឿងនៅឡើយទេ — Admin អាចបន្ថែមតាម /addstory</div>'

    payment_rows = []
    if ACLEDA_INFO:
        payment_rows.append(f"<li><b>ACLEDA:</b> {html.escape(ACLEDA_INFO)}</li>")
    if ABA_INFO:
        payment_rows.append(f"<li><b>ABA:</b> {html.escape(ABA_INFO)}</li>")
    if WING_INFO:
        payment_rows.append(f"<li><b>Wing:</b> {html.escape(WING_INFO)}</li>")
    payment_list = "".join(payment_rows) or "<li>សូមទាក់ទង Admin ដើម្បីទទួលព័ត៌មានបង់ប្រាក់</li>"

    acleda_btn = ""
    if ACLEDA_LINK.startswith(("http://", "https://")):
        safe_link = html.escape(ACLEDA_LINK, quote=True)
        acleda_btn = f'<a class="btn" href="{safe_link}" target="_blank" rel="noopener">💳 បើក ACLEDA / KHQR</a>'

    qr_payload = ACLEDA_LINK or ACLEDA_INFO
    qr_html = ""
    if qr_payload:
        qr_img = f"https://api.qrserver.com/v1/create-qr-code/?size=220x220&data={quote(qr_payload, safe='')}"
        qr_html = f'<div style="margin-top:12px;"><img src="{qr_img}" alt="QR Payment" style="width:180px;height:180px;border-radius:10px;background:#fff;padding:6px;" /></div>'

    bot_url = f"https://t.me/{html.escape(BOT_USERNAME, quote=True)}" if BOT_USERNAME else ""
    bot_btn = (
        f'<a class="btn" href="{bot_url}" target="_blank" rel="noopener">🤖 បើក Telegram Bot (@{html.escape(BOT_USERNAME)})</a>'
        if bot_url
        else ""
    )

    page = f"""<!DOCTYPE html>
<html lang="km">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>VIP Story Bot — Web View</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    :root {{
      --bg: #0f172a;
      --card: #1e293b;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --green: #22c55e;
      --border: #334155;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 16px;
      line-height: 1.5;
    }}
    .container {{ max-width: 720px; margin: 0 auto; }}
    .header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      margin-bottom: 18px;
    }}
    h1 {{ font-size: 1.35rem; margin: 0; }}
    .badge {{
      background: rgba(34, 197, 94, 0.15);
      color: var(--green);
      border: 1px solid rgba(34, 197, 94, 0.4);
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 0.8rem;
      white-space: nowrap;
    }}
    h2 {{ font-size: 1.05rem; margin: 20px 0 10px; color: var(--accent); }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
      gap: 12px;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
    }}
    .plan-title {{ font-weight: 600; }}
    .plan-price {{ font-size: 1.4rem; font-weight: 700; color: var(--accent); margin: 4px 0; }}
    .plan-code {{ font-size: 0.8rem; color: var(--muted); }}
    .story-item {{
      padding: 10px 0;
      border-bottom: 1px solid var(--border);
    }}
    .story-item:last-child {{ border-bottom: none; }}
    .story-title {{ font-weight: 600; }}
    .story-desc {{ font-size: 0.9rem; color: var(--muted); }}
    .muted {{ color: var(--muted); font-size: 0.9rem; }}
    ul {{ margin: 0; padding-left: 18px; }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }}
    .btn {{
      display: inline-block;
      background: var(--accent);
      color: #0f172a;
      font-weight: 600;
      text-decoration: none;
      padding: 10px 14px;
      border-radius: 10px;
      border: none;
      cursor: pointer;
      font-size: 0.9rem;
    }}
    .btn-secondary {{
      background: transparent;
      color: var(--text);
      border: 1px solid var(--border);
    }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>🎬 VIP Story Bot</h1>
      <span class="badge">● Online 24/7</span>
    </div>

    <h2>📦 គម្រោងសមាជិក VIP</h2>
    <div class="grid">{plans_html}</div>

    <h2>💳 ព័ត៌មានបង់ប្រាក់</h2>
    <div class="card">
      <ul>{payment_list}</ul>
      {qr_html}
      <p class="muted" style="margin: 10px 0 0;">
        ក្រោយផ្ទេរប្រាក់ សូមផ្ញើវិក្កយបត្រក្នុង Telegram Bot (ចុច «💳 បង់ប្រាក់») ឬទំនាក់ទំនង Admin៖ <b>{html.escape(ADMIN_CONTACT)}</b>
      </p>
      <div class="actions">
        {bot_btn}
        {acleda_btn}
        <button class="btn btn-secondary" onclick="if (window.Telegram && Telegram.WebApp) Telegram.WebApp.close();">បិទ Web View</button>
      </div>
    </div>

    <h2>📚 បញ្ជីរឿង VIP</h2>
    <div class="card">{stories_html}</div>
  </div>
  <script>
    if (window.Telegram && window.Telegram.WebApp) {{
      Telegram.WebApp.ready();
      Telegram.WebApp.expand();
    }}
  </script>
</body>
</html>"""
    return HTMLResponse(content=page)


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
