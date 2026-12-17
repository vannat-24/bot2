import asyncio
import logging
from datetime import datetime
from aiogram import Bot

from config import CHANNEL_ID, SUPER_ADMIN_IDS
from database import (
    enqueue_channel_removal,
    get_due_reminders,
    get_expired_subscriptions,
    list_due_channel_removals,
    log_admin_action,
    mark_channel_removal_done,
    mark_reminded,
    record_channel_removal_failure,
    record_error_log,
    revoke_subscription,
)

logger = logging.getLogger(__name__)


async def run_expired_check(bot: Bot) -> int:
    expired_users = await get_expired_subscriptions()
    for uid in expired_users:
        await revoke_subscription(uid)
        await enqueue_channel_removal(uid)
        try:
            await bot.send_message(
                uid,
                "⏰ សមាជិកភាព VIP របស់អ្នកបានផុតកំណត់ហើយ។\n"
                "សូមចុច «💳 បង់ប្រាក់» ដើម្បីបន្តសមាជិកភាពថ្មី។",
            )
        except Exception as e:
            logger.warning("Failed to notify expired user %s: %s", uid, e)
    return len(expired_users)


async def process_removal_queue(bot: Bot, limit: int = 50) -> tuple[int, int]:
    """Process due channel removals with durable retry tracking."""
    due = await list_due_channel_removals(limit=limit)
    removed = 0
    failed = 0
    for item in due:
        uid = int(item["user_id"])
        try:
            await bot.ban_chat_member(chat_id=CHANNEL_ID, user_id=uid)
            await bot.unban_chat_member(chat_id=CHANNEL_ID, user_id=uid)
            await mark_channel_removal_done(uid)
            await log_admin_action(
                actor_id=0,
                action_type="channel_remove_expired",
                target_id=uid,
                result_status="ok",
            )
            removed += 1
        except Exception as e:
            failed += 1
            attempts = await record_channel_removal_failure(uid, str(e), backoff_minutes=60)
            logger.warning("Failed to kick expired user %s (attempt %s): %s", uid, attempts, e)
            await record_error_log("scheduler.channel_remove", type(e).__name__, f"uid={uid}: {e}")
            if attempts == 3:
                for admin_id in SUPER_ADMIN_IDS:
                    try:
                        await bot.send_message(
                            admin_id,
                            f"⚠️ មិនអាចដកសមាជិកផុតកំណត់ <code>{uid}</code> ចេញពី Channel បានទេ (បរាជ័យ ៣ ដង)។ សូមពិនិត្យសិទ្ធិ Bot ក្នុង Channel។",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
        await asyncio.sleep(0.05)
    return removed, failed


async def run_reminders_check(bot: Bot) -> int:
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
    return len(due_reminders)


async def check_expired_loop(bot: Bot) -> None:
    while True:
        try:
            await run_expired_check(bot)
            await process_removal_queue(bot)
        except Exception as e:
            logger.exception("Expired check loop error: %s", e)
        await asyncio.sleep(3600)


async def check_reminders_loop(bot: Bot) -> None:
    while True:
        try:
            await run_reminders_check(bot)
        except Exception as e:
            logger.exception("Reminder loop error: %s", e)
        await asyncio.sleep(86400)


async def run_scheduler(bot: Bot) -> None:
    await asyncio.gather(
        check_expired_loop(bot),
        check_reminders_loop(bot),
    )
