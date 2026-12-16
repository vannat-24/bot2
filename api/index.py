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
from pydantic import BaseModel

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
from database import (
    add_auto_reply,
    add_story,
    delete_auto_reply,
    get_all_stories,
    get_setting,
    get_stats,
    get_user_message,
    init_db,
    list_auto_replies,
    list_recent_messages,
    mark_message_replied,
    set_setting,
)
from fsm_storage import DatabaseStorage
from handlers import admin, user
from scheduler import run_expired_check, run_reminders_check

app = FastAPI(title="VIP Story Bot — Telegram Launcher & Auto-Reply Dashboard")
_db_initialized = False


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
        await init_db()
        _db_initialized = True


def _require_admin_secret(x_admin_secret: str | None) -> None:
    if CRON_SECRET and x_admin_secret != CRON_SECRET:
        raise HTTPException(status_code=403, detail="Invalid admin secret")


async def _build_bot_dp() -> tuple[Bot, Dispatcher]:
    token = (await get_setting("bot_token", "")).strip() or BOT_TOKEN
    if not token or token == "YOUR_BOT_TOKEN_HERE":
        raise HTTPException(status_code=500, detail="BOT_TOKEN is not configured")
    bot = Bot(token=token)
    dp = Dispatcher(storage=DatabaseStorage())
    dp.include_router(admin.router)
    dp.include_router(user.router)
    return bot, dp


@app.get("/", response_class=HTMLResponse)
@app.get("/webview", response_class=HTMLResponse)
async def web_view() -> HTMLResponse:
    stories = []
    stats = {"total_users": 0, "active_subs": 0, "revenue": 0}
    try:
        await _ensure_db()
        stories = await get_all_stories()
        stats = await get_stats()
    except Exception:
        pass

    plans_html = "".join(
        f"""
        <div class="plan-card">
          <div class="plan-badge">{html.escape(code.upper())}</div>
          <div class="plan-title">{html.escape(str(info['label']))}</div>
          <div class="plan-price">${html.escape(str(info['price']))}</div>
          <a class="plan-btn" href="https://t.me/{html.escape(BOT_USERNAME, quote=True)}?start=pay_{html.escape(code, quote=True)}" target="_blank" rel="noopener">ជ្រើសរើសគម្រោង</a>
        </div>
        """
        for code, info in PLANS.items()
    )

    if stories:
        stories_html = "".join(
            f"""
            <div class="list-item">
              <div>
                <div class="item-title">🎬 {html.escape(str(s.get('title', '')))}</div>
                <div class="item-sub">{html.escape(str(s.get('description', '') or 'រឿង VIP ក្នុង Private Channel'))}</div>
              </div>
              <span class="pill">#{html.escape(str(s.get('id', '')))}</span>
            </div>
            """
            for s in stories[:30]
        )
    else:
        stories_html = '<div class="empty">មិនទាន់មានបញ្ជីរឿងនៅឡើយទេ — Admin អាចបន្ថែមខាងក្រោម ឬតាម /addstory</div>'

    payment_rows = []
    if ACLEDA_INFO:
        payment_rows.append(f"<li><b>ACLEDA:</b> <code>{html.escape(ACLEDA_INFO)}</code></li>")
    if ABA_INFO:
        payment_rows.append(f"<li><b>ABA:</b> <code>{html.escape(ABA_INFO)}</code></li>")
    if WING_INFO:
        payment_rows.append(f"<li><b>Wing:</b> <code>{html.escape(WING_INFO)}</code></li>")
    payment_list = "".join(payment_rows) or "<li>សូមទាក់ទង Admin ដើម្បីទទួលព័ត៌មានបង់ប្រាក់</li>"

    acleda_btn = ""
    if ACLEDA_LINK.startswith(("http://", "https://")):
        safe_link = html.escape(ACLEDA_LINK, quote=True)
        acleda_btn = f'<a class="btn btn-outline" href="{safe_link}" target="_blank" rel="noopener">💳 បើក ACLEDA / KHQR</a>'

    qr_payload = ACLEDA_LINK or ACLEDA_INFO
    qr_html = ""
    if qr_payload:
        qr_img = f"https://api.qrserver.com/v1/create-qr-code/?size=240x240&data={quote(qr_payload, safe='')}"
        qr_html = f'<div class="qr-box"><img src="{qr_img}" alt="QR Payment" /><div class="qr-cap">ស្កេន QR ដើម្បីបង់ប្រាក់</div></div>'

    bot_url = f"https://t.me/{html.escape(BOT_USERNAME, quote=True)}"
    bot_label = f"@{html.escape(BOT_USERNAME)}"

    page = f"""<!DOCTYPE html>
<html lang="km">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>VIP Story Bot — Telegram Launcher & Auto-Reply Dashboard</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    :root {{
      --bg: #0b1120;
      --surface: #111827;
      --card: #1e293b;
      --text: #f8fafc;
      --muted: #94a3b8;
      --primary: #38bdf8;
      --primary-dark: #0284c7;
      --green: #22c55e;
      --amber: #f59e0b;
      --red: #ef4444;
      --border: #334155;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at top right, #172554 0%, var(--bg) 55%);
      color: var(--text);
      min-height: 100vh;
      line-height: 1.5;
    }}
    .wrap {{ max-width: 960px; margin: 0 auto; padding: 18px 16px 48px; }}
    .topbar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 18px;
      background: rgba(30, 41, 59, 0.85);
      backdrop-filter: blur(10px);
      border: 1px solid var(--border);
      border-radius: 16px;
      margin-bottom: 18px;
    }}
    .brand {{ display: flex; align-items: center; gap: 12px; }}
    .logo {{
      width: 42px; height: 42px; border-radius: 12px;
      background: linear-gradient(135deg, var(--primary), #6366f1);
      display: grid; place-items: center; font-size: 1.3rem;
    }}
    .brand h1 {{ margin: 0; font-size: 1.15rem; }}
    .brand p {{ margin: 0; font-size: 0.8rem; color: var(--muted); }}
    .status-pill {{
      display: inline-flex; align-items: center; gap: 6px;
      background: rgba(34, 197, 94, 0.14);
      color: var(--green);
      border: 1px solid rgba(34, 197, 94, 0.35);
      padding: 5px 12px; border-radius: 999px; font-size: 0.8rem; font-weight: 600;
    }}
    .tabs {{
      display: flex; flex-wrap: wrap; gap: 8px;
      margin-bottom: 18px;
    }}
    .tab-btn {{
      background: var(--card);
      color: var(--muted);
      border: 1px solid var(--border);
      padding: 9px 14px;
      border-radius: 10px;
      font-weight: 600;
      font-size: 0.88rem;
      cursor: pointer;
      transition: all .15s;
    }}
    .tab-btn.active {{
      background: var(--primary);
      color: #0b1120;
      border-color: var(--primary);
    }}
    .panel {{ display: none; }}
    .panel.active {{ display: block; }}
    .stats-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }}
    .stat-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px 16px;
    }}
    .stat-label {{ font-size: 0.8rem; color: var(--muted); }}
    .stat-val {{ font-size: 1.5rem; font-weight: 700; margin-top: 4px; color: var(--primary); }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 18px;
      margin-bottom: 16px;
    }}
    .card h2 {{ margin: 0 0 12px; font-size: 1.05rem; color: var(--primary); }}
    .plans-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 12px;
    }}
    .plan-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .plan-badge {{
      align-self: flex-start;
      background: rgba(56, 189, 248, 0.15);
      color: var(--primary);
      padding: 2px 8px;
      border-radius: 6px;
      font-size: 0.75rem;
      font-weight: 700;
    }}
    .plan-title {{ font-weight: 600; }}
    .plan-price {{ font-size: 1.55rem; font-weight: 800; color: var(--text); }}
    .plan-btn {{
      margin-top: auto;
      text-align: center;
      text-decoration: none;
      background: var(--primary);
      color: #0b1120;
      font-weight: 700;
      padding: 9px 12px;
      border-radius: 10px;
      font-size: 0.86rem;
    }}
    .pay-flex {{
      display: flex;
      flex-wrap: wrap;
      gap: 20px;
      align-items: center;
      justify-content: space-between;
    }}
    .pay-info {{ flex: 1; min-width: 240px; }}
    .qr-box {{
      background: #fff;
      color: #0f172a;
      padding: 10px;
      border-radius: 14px;
      text-align: center;
    }}
    .qr-box img {{ width: 170px; height: 170px; display: block; }}
    .qr-cap {{ font-size: 0.75rem; font-weight: 700; margin-top: 4px; }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }}
    .btn {{
      display: inline-flex; align-items: center; gap: 6px;
      background: var(--primary);
      color: #0b1120;
      font-weight: 700;
      text-decoration: none;
      padding: 10px 15px;
      border-radius: 10px;
      border: none;
      cursor: pointer;
      font-size: 0.88rem;
    }}
    .btn-outline {{
      background: transparent;
      color: var(--text);
      border: 1px solid var(--border);
    }}
    .btn-danger {{
      background: rgba(239, 68, 68, 0.16);
      color: var(--red);
      border: 1px solid rgba(239, 68, 68, 0.35);
      padding: 6px 10px;
      font-size: 0.78rem;
    }}
    .list-item {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
      padding: 12px 0;
      border-bottom: 1px solid var(--border);
    }}
    .list-item:last-child {{ border-bottom: none; }}
    .item-title {{ font-weight: 600; }}
    .item-sub {{ font-size: 0.86rem; color: var(--muted); margin-top: 2px; }}
    .pill {{
      background: var(--surface);
      border: 1px solid var(--border);
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 0.75rem;
      color: var(--muted);
      white-space: nowrap;
    }}
    .pill-open {{ color: var(--amber); border-color: rgba(245, 158, 11, 0.4); }}
    .pill-replied {{ color: var(--green); border-color: rgba(34, 197, 94, 0.4); }}
    .form-row {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }}
    input, textarea {{
      width: 100%;
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
      font-family: inherit;
      font-size: 0.9rem;
    }}
    .empty {{ color: var(--muted); font-size: 0.9rem; padding: 8px 0; }}
    code {{ background: rgba(15, 23, 42, 0.8); padding: 2px 6px; border-radius: 6px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="topbar">
      <div class="brand">
        <div class="logo">🎬</div>
        <div>
          <h1>VIP Story Bot — Telegram Launcher</h1>
          <p>Auto-Reply Bot, Payment QR &amp; Message Management ({bot_label})</p>
        </div>
      </div>
      <div style="display:flex;gap:8px;align-items:center;">
        <span class="status-pill">● Online 24/7</span>
        <a class="btn" href="{bot_url}" target="_blank" rel="noopener">🤖 បើក Telegram Bot</a>
      </div>
    </div>

    <div class="tabs">
      <button class="tab-btn active" onclick="switchTab('home', this)">🏠 ទំព័រដើម &amp; QR</button>
      <button class="tab-btn" onclick="switchTab('autoreply', this)">🤖 Auto-Reply</button>
      <button class="tab-btn" onclick="switchTab('messages', this)">💬 គ្រប់គ្រងសារ</button>
      <button class="tab-btn" onclick="switchTab('stories', this)">📚 បញ្ជីរឿង</button>
      <button class="tab-btn" onclick="switchTab('settings', this)">⚙️ Token &amp; AI</button>
    </div>

    <div id="tab-home" class="panel active">
      <div class="stats-grid">
        <div class="stat-card"><div class="stat-label">👥 អ្នកប្រើប្រាស់សរុប</div><div class="stat-val">{stats['total_users']}</div></div>
        <div class="stat-card"><div class="stat-label">⭐ សមាជិក VIP Active</div><div class="stat-val">{stats['active_subs']}</div></div>
        <div class="stat-card"><div class="stat-label">💰 ចំណូលសរុប</div><div class="stat-val">${stats['revenue']:.2f}</div></div>
      </div>

      <div class="card">
        <h2>📦 គម្រោងសមាជិក VIP</h2>
        <div class="plans-grid">{plans_html}</div>
      </div>

      <div class="card">
        <h2>💳 ស្កេន QR &amp; ព័ត៌មានបង់ប្រាក់</h2>
        <div class="pay-flex">
          <div class="pay-info">
            <ul style="margin:0;padding-left:18px;">{payment_list}</ul>
            <p class="item-sub" style="margin-top:10px;">
              ក្រោយផ្ទេរប្រាក់ សូមផ្ញើរូបវិក្កយបត្រក្នុង Telegram Bot ({bot_label}) ឬទំនាក់ទំនង Admin៖ <b>{html.escape(ADMIN_CONTACT)}</b>
            </p>
            <div class="actions">
              <a class="btn" href="{bot_url}" target="_blank" rel="noopener">🚀 ផ្ញើវិក្កយបត្រក្នុង Bot</a>
              {acleda_btn}
            </div>
          </div>
          {qr_html}
        </div>
      </div>
    </div>

    <div id="tab-autoreply" class="panel">
      <div class="card">
        <h2>🔐 Admin Secret (សម្រាប់គ្រប់គ្រង Auto-Reply &amp; សារ)</h2>
        <div class="form-row">
          <input id="admin-secret" type="password" placeholder="បញ្ចូល CRON_SECRET របស់អ្នក..." />
          <button class="btn" onclick="saveSecret()">រក្សាទុក &amp; ផ្ទុកទិន្នន័យ</button>
        </div>
      </div>

      <div class="card">
        <h2>➕ បន្ថែម Auto-Reply Rule</h2>
        <div class="form-row">
          <input id="ar-keyword" placeholder="ពាក្យគន្លឹះ (ឧ. សួស្តី)" />
          <textarea id="ar-reply" rows="2" placeholder="សារឆ្លើយតបដោយស្វ័យប្រវត្តិ..."></textarea>
          <button class="btn" onclick="createAutoReply()">រក្សាទុក Auto-Reply</button>
        </div>
        <div id="ar-list"><div class="empty">សូមបញ្ចូល Admin Secret ដើម្បីមើល និងគ្រប់គ្រង Auto-Reply។</div></div>
      </div>
    </div>

    <div id="tab-messages" class="panel">
      <div class="card">
        <h2>💬 ប្រអប់សារ User (Message Management)</h2>
        <div class="actions" style="margin-top:0;margin-bottom:12px;">
          <button class="btn btn-outline" onclick="loadMessages()">🔄 Refresh សារ</button>
        </div>
        <div id="msg-list"><div class="empty">សូមបញ្ចូល Admin Secret នៅ Tab Auto-Reply ជាមុនសិន។</div></div>
      </div>
    </div>

    <div id="tab-stories" class="panel">
      <div class="card">
        <h2>📚 បញ្ជីរឿង VIP</h2>
        <div id="stories-list">{stories_html}</div>
      </div>
    </div>

    <div id="tab-settings" class="panel">
      <div class="card">
        <h2>⚙️ រក្សាទុក Telegram Token &amp; AI Reply (Gemini)</h2>
        <p class="item-sub" style="margin-bottom:12px;">
          ត្រូវបញ្ចូល Admin Secret នៅ Tab Auto-Reply ជាមុនសិន។ ប្រអប់ Token / API Key អាចទុកទទេបើមិនចង់ប្តូរ។
        </p>
        <div class="form-row">
          <input id="set-bot-token" type="password" placeholder="Telegram BOT_TOKEN (ស្ថានភាព៖ ពិនិត្យ...)" />
          <input id="set-bot-username" placeholder="Bot Username (ឧ. sok_heng_bot)" />
          <input id="set-gemini-key" type="password" placeholder="Gemini API Key (សម្រាប់ AI Reply)" />
          <select id="set-ai-enabled" style="width:100%;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:10px;padding:10px 12px;">
            <option value="1">🤖 AI Reply: បើក (ON)</option>
            <option value="0">🤖 AI Reply: បិទ (OFF)</option>
          </select>
          <textarea id="set-ai-prompt" rows="3" placeholder="AI System Prompt (ស្រេចចិត្ត — ការណែនាំរបៀបឱ្យ AI ឆ្លើយតប)..."></textarea>
        </div>
        <div class="actions">
          <button class="btn" onclick="saveSettings()">💾 Save Token &amp; AI Settings</button>
          <button class="btn btn-outline" onclick="registerWebhookNow()">🔗 Set Webhook Now</button>
        </div>
        <div id="set-status" class="item-sub" style="margin-top:10px;"></div>
      </div>
    </div>
  </div>

  <script>
    const secretInput = document.getElementById('admin-secret');
    secretInput.value = localStorage.getItem('story_bot_admin_secret') || '';

    function getSecret() {{
      return (secretInput.value || '').trim();
    }}

    function saveSecret() {{
      localStorage.setItem('story_bot_admin_secret', getSecret());
      loadAutoReplies();
      loadMessages();
    }}

    function switchTab(name, btn) {{
      document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      document.getElementById('tab-' + name).classList.add('active');
      btn.classList.add('active');
      if (name === 'autoreply' && getSecret()) loadAutoReplies();
      if (name === 'messages' && getSecret()) loadMessages();
      if (name === 'settings' && getSecret()) loadSettings();
    }}

    function esc(s) {{
      return String(s || '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
    }}

    async function loadAutoReplies() {{
      const s = getSecret();
      if (!s) return;
      const res = await fetch('/api/admin/replies', {{ headers: {{ 'X-Admin-Secret': s }} }});
      const el = document.getElementById('ar-list');
      if (!res.ok) {{ el.innerHTML = '<div class="empty">❌ Admin Secret មិនត្រឹមត្រូវទេ។</div>'; return; }}
      const data = await res.json();
      if (!data.items.length) {{ el.innerHTML = '<div class="empty">មិនទាន់មាន Auto-Reply rules ទេ។</div>'; return; }}
      el.innerHTML = data.items.map(r => `
        <div class="list-item">
          <div>
            <div class="item-title">🔑 <code>${{esc(r.keyword)}}</code></div>
            <div class="item-sub">${{esc(r.reply_text)}}</div>
          </div>
          <button class="btn btn-danger" onclick="delAutoReply(${{r.id}})">លុប</button>
        </div>
      `).join('');
    }}

    async function createAutoReply() {{
      const s = getSecret();
      const keyword = document.getElementById('ar-keyword').value.trim();
      const reply_text = document.getElementById('ar-reply').value.trim();
      if (!s || !keyword || !reply_text) return alert('សូមបំពេញ Secret, Keyword និង Reply');
      const res = await fetch('/api/admin/replies', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json', 'X-Admin-Secret': s }},
        body: JSON.stringify({{ keyword, reply_text }})
      }});
      if (res.ok) {{
        document.getElementById('ar-keyword').value = '';
        document.getElementById('ar-reply').value = '';
        loadAutoReplies();
      }} else alert('បរាជ័យ! ពិនិត្យ Admin Secret');
    }}

    async function delAutoReply(id) {{
      const s = getSecret();
      await fetch('/api/admin/replies/' + id, {{ method: 'DELETE', headers: {{ 'X-Admin-Secret': s }} }});
      loadAutoReplies();
    }}

    async function loadMessages() {{
      const s = getSecret();
      if (!s) return;
      const res = await fetch('/api/admin/messages', {{ headers: {{ 'X-Admin-Secret': s }} }});
      const el = document.getElementById('msg-list');
      if (!res.ok) {{ el.innerHTML = '<div class="empty">❌ Admin Secret មិនត្រឹមត្រូវទេ។</div>'; return; }}
      const data = await res.json();
      if (!data.items.length) {{ el.innerHTML = '<div class="empty">មិនទាន់មានសារពី User ទេ។</div>'; return; }}
      el.innerHTML = data.items.map(m => `
        <div class="list-item" style="flex-direction:column;">
          <div style="display:flex;justify-content:space-between;width:100%;gap:8px;">
            <div class="item-title">#${{m.id}} • ${{esc(m.full_name || m.username || m.user_id)}} <code>${{m.user_id}}</code></div>
            <span class="pill ${{m.status === 'replied' ? 'pill-replied' : 'pill-open'}}">${{m.status === 'replied' ? '🟢 Replied' : '🟡 Open'}}</span>
          </div>
          <div class="item-sub">📝 ${{esc(m.message_text)}}</div>
          ${{m.reply_text ? `<div class="item-sub" style="color:var(--green);">↪️ ${{esc(m.reply_text)}}</div>` : ''}}
          <div class="form-row" style="width:100%;margin-top:6px;margin-bottom:0;">
            <input id="reply-input-${{m.id}}" placeholder="សរសេរសារឆ្លើយតបទៅ User..." />
            <button class="btn" onclick="sendReply(${{m.id}})">ផ្ញើ</button>
          </div>
        </div>
      `).join('');
    }}

    async function sendReply(id) {{
      const s = getSecret();
      const input = document.getElementById('reply-input-' + id);
      const reply_text = (input.value || '').trim();
      if (!s || !reply_text) return;
      const res = await fetch('/api/admin/messages/' + id + '/reply', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json', 'X-Admin-Secret': s }},
        body: JSON.stringify({{ reply_text }})
      }});
      if (res.ok) loadMessages();
      else alert('មិនអាចផ្ញើសារបានទេ');
    }}

    async function loadSettings() {{
      const s = getSecret();
      if (!s) return;
      const res = await fetch('/api/admin/settings', {{ headers: {{ 'X-Admin-Secret': s }} }});
      const st = document.getElementById('set-status');
      if (!res.ok) {{ st.textContent = '❌ Admin Secret មិនត្រឹមត្រូវទេ។'; return; }}
      const d = await res.json();
      document.getElementById('set-bot-token').placeholder = d.bot_token_configured ? 'Telegram BOT_TOKEN (បានរក្សាទុក: ' + d.bot_token_masked + ')' : 'Telegram BOT_TOKEN (មិនទាន់ដាក់)';
      document.getElementById('set-bot-username').value = d.bot_username || '';
      document.getElementById('set-gemini-key').placeholder = d.gemini_configured ? 'Gemini API Key (បានរក្សាទុក: ' + d.gemini_masked + ')' : 'Gemini API Key (មិនទាន់ដាក់)';
      document.getElementById('set-ai-enabled').value = d.ai_enabled || '1';
      document.getElementById('set-ai-prompt').value = d.ai_system_prompt || '';
      st.textContent = d.gemini_configured ? '✅ AI Reply រួចរាល់!' : '⚠️ សូមបញ្ចូល Gemini API Key ដើម្បីបើក AI Reply។';
    }}

    async function saveSettings() {{
      const s = getSecret();
      if (!s) return alert('សូមបញ្ចូល Admin Secret នៅ Tab Auto-Reply ជាមុនសិន');
      const payload = {{
        bot_token: document.getElementById('set-bot-token').value.trim() || null,
        bot_username: document.getElementById('set-bot-username').value.trim() || null,
        gemini_api_key: document.getElementById('set-gemini-key').value.trim() || null,
        ai_enabled: document.getElementById('set-ai-enabled').value,
        ai_system_prompt: document.getElementById('set-ai-prompt').value.trim()
      }};
      const res = await fetch('/api/admin/settings', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json', 'X-Admin-Secret': s }},
        body: JSON.stringify(payload)
      }});
      if (res.ok) {{
        document.getElementById('set-bot-token').value = '';
        document.getElementById('set-gemini-key').value = '';
        document.getElementById('set-status').textContent = '✅ បានរក្សាទុក Token & AI Settings រួចរាល់!';
        loadSettings();
      }} else alert('❌ មិនអាចរក្សាទុកបានទេ');
    }}

    async function registerWebhookNow() {{
      const s = getSecret();
      if (!s) return alert('សូមបញ្ចូល Admin Secret ជាមុនសិន');
      const res = await fetch('/api/set-webhook?secret=' + encodeURIComponent(s));
      const d = await res.json();
      document.getElementById('set-status').textContent = res.ok ? ('✅ Webhook: ' + d.webhook_url) : '❌ Set Webhook បរាជ័យ';
    }}

    if (window.Telegram && window.Telegram.WebApp) {{
      Telegram.WebApp.ready();
      Telegram.WebApp.expand();
    }}
    if (getSecret()) {{
      loadAutoReplies();
      loadMessages();
    }}
  </script>
</body>
</html>"""
    return HTMLResponse(content=page)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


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

    bot, _ = await _build_bot_dp()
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
    if WEBHOOK_SECRET and x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    await _ensure_db()
    payload = await request.json()
    update = Update.model_validate(payload)

    bot, dp = await _build_bot_dp()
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
    bot, _ = await _build_bot_dp()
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

    bot, _ = await _build_bot_dp()
    try:
        await bot.set_webhook(
            url=webhook_url,
            secret_token=WEBHOOK_SECRET or None,
            drop_pending_updates=True,
        )
    finally:
        await bot.session.close()

    return {"ok": True, "webhook_url": webhook_url}
