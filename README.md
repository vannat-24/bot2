# Heng Story Telegram Bot

Telegram VIP Channel Bot built with Python, `aiogram 3.x`, and `SQLite`.

## ការដំឡើងលើ Render.com

### វិធីទី ១៖ ប្រើ Blueprint (`render.yaml`) — ណែនាំសម្រាប់ 24/7 + រក្សាទុក Database
1. ចូលទៅ [Render Dashboard](https://dashboard.render.com/) → ចុច **New +** → **Blueprint**។
2. ភ្ជាប់ GitHub Repo `vannat-24/heng_telegram_bot`។
3. Render នឹងអាន `render.yaml` ដោយស្វ័យប្រវត្តិ (ប្រើ Background Worker + Persistent Disk `/var/data`)។
4. បំពេញ Environment Variables ខាងក្រោមក្នុង Render៖
   - `BOT_TOKEN`
   - `CHANNEL_ID`
   - `ADMIN_IDS`
   - `ADMIN_CONTACT`
   - `ACLEDA_INFO`
   - `ACLEDA_LINK`
   - `ABA_INFO` (ទុកទទេបើមិនប្រើ)
   - `WING_INFO` (ទុកទទេបើមិនប្រើ)
5. ចុច **Apply** / **Deploy**។

### វិធីទី ២៖ បង្កើតជា Manual Service លើ Render
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `python main.py`
- **Environment Variables:** ដាក់ដូចក្នុង `.env.example` (ប្រសិនបើមាន Persistent Disk សូមដាក់ `DB_PATH=/var/data/story_bot.db`)។

> **ចំណាំសំខាន់៖**
> - គម្រោង **Free Web Service** លើ Render នឹង sleep ក្រោយ 15 នាទីដែលគ្មាន Traffic ហើយមិនរក្សាទុក File `story_bot.db` ពេល Restart ទេ។
> - សម្រាប់ដំណើរការ 24/7 និងរក្សាទុកទិន្នន័យ SQLite សូមប្រើ **Background Worker + Disk** (`render.yaml`) ឬ VPS។
