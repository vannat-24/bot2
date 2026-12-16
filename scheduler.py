import asyncio
import logging
from datetime import datetime
from aiogram import Bot

from config import CHANNEL_ID
from database import (
    get_due_reminders,
    get_expired_subscriptions,
    mark_reminded,
    revoke_subscription,
)

logger = logging.getLogger(__name__)


async def check_expired_loop(bot: Bot) -> None:
    while True:
        try:
            expired_users = await get_expired_subscriptions()
            for uid in expired_users:
                await revoke_subscription(uid)
                try:
                    await bot.ban_chat_member(chat_id=CHANNEL_ID, user_id=uid)
                    await bot.unban_chat_member(chat_id=CHANNEL_ID, user_id=uid)
                except Exception as e:
                    logger.warning("Failed to kick expired user %s: %s", uid, e)

                try:
                    await bot.send_message(
                        uid,
                        "⏰ សមាជិកភាព VIP របស់អ្នកបានផុតកំណត់ហើយ។\n"
                        "សូមចុច «💳 បង់ប្រាក់» ដើម្បីបន្តសមាជិកភាពថ្មី។",
                    )
                except Exception as e:
                    logger.warning("Failed to notify expired user %s: %s", uid, e)
        except Exception as e:
            logger.exception("Expired check loop error: %s", e)

        await asyncio.sleep(3600)


async def check_reminders_loop(bot: Bot) -> None:
    while True:
        try:
            due_reminders = await get_due_reminders()
            for uid, exp_iso in due_reminders:
                exp_str = datetime.fromisoformat(exp_iso).strftime("%Y-%m-%d %H:%M UTC")
                try:
                    await bot.send_message(
                        uid,
                        f"🔔 រំលឹក៖ សមាជិកភាព VIP របស់អ្នកនឹងផុតកំណត់ក្នុងរយៈពេល ៣ ថ្ងៃទៀត ({exp_str})។\n"
                        "សូមត្រៀមបន្តសមាជិកភាពដើម្បីកុំឱ្យដាច់ការទស្សនា!",
                    )
                except Exception as e:
                    logger.warning("Failed to send reminder to user %s: %s", uid, e)
                await mark_reminded(uid)
        except Exception as e:
            logger.exception("Reminder loop error: %s", e)

        await asyncio.sleep(86400)


async def run_scheduler(bot: Bot) -> None:
    await asyncio.gather(
        check_expired_loop(bot),
        check_reminders_loop(bot),
    )
