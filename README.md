# Khmer Movie Telegram Bot

Telegram bot for managing a paid private channel membership. It accepts payment
receipt screenshots in Telegram, lets admins approve or reject them, creates
single-use channel invite links, and reminds or removes members when their
subscription expires.

## Bot roles

- **User:** browses the membership plan, sends a payment receipt, and checks
  their subscription status.
- **Admin:** reviews receipts and manages memberships with `/pending`, `/grant`,
  and `/revoke`.
- **Super Admin:** has Admin permissions and manages bot admins with
  `/admins`, `/addadmin <telegram_user_id>`, and
  `/removeadmin <telegram_user_id>`. Other operational commands (for example
  `/stats`, `/broadcast`, and reply/story management) are Super Admin only.

Set the first Super Admin in `SUPER_ADMIN_IDS`. Admin IDs set in
`ADMIN_IDS` are fixed environment-level admins; Super Admins can add and remove
additional admins from Telegram. At least one Super Admin is required.

## Configure a separate bot

1. Create a **new bot** with Telegram's BotFather and keep its token private.
2. Create the new private channel, add the new bot as an administrator, and
   allow it to invite and remove members.
3. Get the new channel ID and Telegram numeric IDs for the first Super Admin
   and any environment-level admins.
4. Create a **new Vercel project** for this bot. Configure the environment
   variables below in Vercel; do not reuse the old bot's token, channel ID,
   database, or Vercel secrets.
5. Use a new persistent PostgreSQL database for `DATABASE_URL`. Vercel's
   serverless filesystem is temporary, so SQLite (`DB_PATH`) is suitable for
   local development only and should not be used for production data.
6. Deploy, then register the Telegram webhook by opening
   `https://<your-vercel-domain>/api/set-webhook?secret=<CRON_SECRET>`.
   Keep the secret private. The endpoint returns the webhook URL on success.

This project uses the existing Vercel webhook/API approach. `render.yaml` is
not needed for this deployment.

## Environment variables

| Variable | Purpose |
| --- | --- |
| `BOT_TOKEN` | Token for the new bot from BotFather |
| `BOT_NAME` | Display name; defaults to `Khmer Movie` |
| `BOT_USERNAME` | New bot username without `@` |
| `CHANNEL_ID` | ID of the new private Telegram channel |
| `SUPER_ADMIN_IDS` | Comma-separated Telegram numeric IDs of Super Admins |
| `ADMIN_IDS` | Optional comma-separated environment-level Admin IDs |
| `DATABASE_URL` | URL for the new persistent PostgreSQL database |
| `WEBHOOK_SECRET` | Secret Telegram sends to verify webhook requests |
| `CRON_SECRET` | Secret for protected admin API, cron, and webhook registration |
| `ADMIN_CONTACT` | Public support contact shown to users |
| `ACLEDA_INFO`, `ACLEDA_LINK`, `ABA_INFO`, `WING_INFO` | Optional payment instructions |
| `KHQR_IMAGE_PATH` | Optional fallback path to KHQR image (per-plan `assets/khqr_1m.jpg` and `assets/khqr_3m.jpg` are used first) |
| `CURRENCY_SYMBOL` | Defaults to `$` |
| `MONTHLY_PRICE_USD` | 1-month plan price; defaults to `1.25` |
| `THREE_MONTH_PRICE_USD` | 3-month plan price; defaults to `3` |
| `DB_PATH` | SQLite path for local development; defaults to `khmer_movie_bot.db` |

The membership plans are **១ ខែ (30 ថ្ងៃ) for 1.25$** and **៣ ខែ (90 ថ្ងៃ) for 3$**. Payment account
details are intentionally empty until configured. If no payment details are
set, the bot asks users to contact the Admin. Users send receipt screenshots
to the bot and an Admin or Super Admin approves them.

Bot token, channel, payment instructions, and plan price are deployment
settings managed in the Vercel project environment; they are not editable from
Telegram. Redeploy after changing environment variables.

For local development, copy `.env.example` to `.env`, fill in test credentials,
then run:

```powershell
pip install -r requirements.txt
python main.py
```

Do not commit `.env` or share bot tokens, database URLs, or webhook secrets.
