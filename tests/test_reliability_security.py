import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.fsm.storage.base import StorageKey
from fastapi import HTTPException

import api.index as vercel_api
import database
import scheduler
from fsm_storage import DatabaseStorage
from handlers.admin import require_super_admin


class ReliabilitySecurityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_rel.db")
        self.patchers = [
            patch.object(database, "USE_POSTGRES", False),
            patch.object(database, "DB_PATH", self.db_path),
            patch.object(database, "ADMIN_IDS", [202]),
            patch.object(database, "SUPER_ADMIN_IDS", [101]),
        ]
        for p in self.patchers:
            p.start()
        await database.init_db()

    async def asyncTearDown(self) -> None:
        for p in reversed(self.patchers):
            p.stop()
        self.temp_dir.cleanup()

    async def test_webhook_fails_closed_when_secret_missing_on_vercel(self) -> None:
        fake_req = SimpleNamespace(json=AsyncMock(return_value={}))
        with (
            patch.object(vercel_api, "WEBHOOK_SECRET", ""),
            patch.dict(os.environ, {"VERCEL": "1"}),
        ):
            with self.assertRaises(HTTPException) as err:
                await vercel_api.telegram_webhook(fake_req, x_telegram_bot_api_secret_token=None)
        self.assertEqual(err.exception.status_code, 500)

    async def test_webhook_and_cron_reject_invalid_secrets(self) -> None:
        fake_req = SimpleNamespace(json=AsyncMock(return_value={}))
        with patch.object(vercel_api, "WEBHOOK_SECRET", "real-webhook-secret"):
            with self.assertRaises(HTTPException) as err:
                await vercel_api.telegram_webhook(fake_req, x_telegram_bot_api_secret_token="wrong")
        self.assertEqual(err.exception.status_code, 403)

        with patch.object(vercel_api, "CRON_SECRET", "real-cron-secret"):
            with self.assertRaises(HTTPException) as err2:
                await vercel_api.cron_job(authorization="Bearer wrong", secret=None)
        self.assertEqual(err2.exception.status_code, 403)

    async def test_duplicate_update_id_and_failure_release(self) -> None:
        self.assertTrue(await database.claim_update(9001))
        self.assertFalse(await database.claim_update(9001))

        await database.release_update_on_failure(9001)
        self.assertTrue(await database.claim_update(9001))
        await database.mark_update_completed(9001)
        self.assertFalse(await database.claim_update(9001))

    async def test_duplicate_payment_approval_prevented(self) -> None:
        pay_id = await database.create_pending_payment(555, "1m", "file-id-1")
        self.assertTrue(await database.update_pending_payment_status(pay_id, "approved"))
        self.assertFalse(await database.update_pending_payment_status(pay_id, "approved"))
        self.assertFalse(await database.update_pending_payment_status(pay_id, "rejected"))

    async def test_expired_subscription_and_durable_removal_retry(self) -> None:
        await database.grant_subscription(777, "1m", days=-1, price=4000)
        fake_bot = SimpleNamespace(
            send_message=AsyncMock(),
            ban_chat_member=AsyncMock(side_effect=RuntimeError("temporary tg error")),
            unban_chat_member=AsyncMock(),
        )
        with patch.object(scheduler, "SUPER_ADMIN_IDS", [101]):
            revoked = await scheduler.run_expired_check(fake_bot)
            self.assertEqual(revoked, 1)

            removed, failed = await scheduler.process_removal_queue(fake_bot)
            self.assertEqual((removed, failed), (0, 1))

            # Simulate retry time elapsed and Telegram recovering
            due = await database.list_due_channel_removals()
            self.assertEqual(due, [])  # Backed off for 60m

            fake_bot.ban_chat_member = AsyncMock()
            await database.enqueue_channel_removal(777)
            # Force next_retry_at to past in test DB
            import aiosqlite
            past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("UPDATE channel_removal_queue SET next_retry_at = ? WHERE user_id = 777", (past,))
                await db.commit()

            removed2, failed2 = await scheduler.process_removal_queue(fake_bot)
            self.assertEqual((removed2, failed2), (1, 0))
            self.assertEqual(await database.list_due_channel_removals(), [])

    async def test_duplicate_cron_execution_blocked_by_lock(self) -> None:
        self.assertTrue(await database.acquire_cron_lock("daily_cron", ttl_seconds=300))
        self.assertFalse(await database.acquire_cron_lock("daily_cron", ttl_seconds=300))
        await database.release_cron_lock("daily_cron")
        self.assertTrue(await database.acquire_cron_lock("daily_cron", ttl_seconds=300))

    async def test_fsm_persistence_and_audit_permissions(self) -> None:
        storage = DatabaseStorage()
        key = StorageKey(bot_id=1, chat_id=10, user_id=20)
        await storage.set_state(key, "PaymentState:waiting_for_screenshot")
        await storage.set_data(key, {"plan": "1m"})
        self.assertEqual(await storage.get_state(key), "PaymentState:waiting_for_screenshot")
        self.assertEqual(await storage.get_data(key), {"plan": "1m"})

        await database.log_admin_action(101, "approve_payment", 20, "pending", "approved:1m")
        logs = await database.list_admin_audit_logs(limit=5)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["action_type"], "approve_payment")

        regular_admin_msg = SimpleNamespace(
            from_user=SimpleNamespace(id=202),
            answer=AsyncMock(),
        )
        with patch("handlers.admin.SUPER_ADMIN_IDS", [101]):
            self.assertFalse(await require_super_admin(regular_admin_msg))
            regular_admin_msg.answer.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
