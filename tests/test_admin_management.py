import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import config
import database
import api.index as vercel_api
from fastapi import HTTPException
from handlers.admin import AdminFilter, cmd_checkchannel
import handlers.admin as admin_handlers


class AdminManagementTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.patchers = [
            patch.object(database, "USE_POSTGRES", False),
            patch.object(
                database,
                "DB_PATH",
                os.path.join(self.temp_dir.name, "test.db"),
            ),
            patch.object(database, "ADMIN_IDS", [202]),
            patch.object(database, "SUPER_ADMIN_IDS", [101]),
        ]
        for patcher in self.patchers:
            patcher.start()
        await database.init_db()

    async def asyncTearDown(self) -> None:
        for patcher in reversed(self.patchers):
            patcher.stop()
        self.temp_dir.cleanup()

    async def test_admin_add_remove_and_filter(self) -> None:
        admin_filter = AdminFilter()

        def event(user_id: int) -> SimpleNamespace:
            return SimpleNamespace(from_user=SimpleNamespace(id=user_id))

        self.assertEqual(await database.get_admin_ids(), [101, 202])
        self.assertTrue(await admin_filter(event(101)))
        self.assertFalse(await admin_filter(event(999)))

        await database.add_managed_admin(303)
        self.assertTrue(await admin_filter(event(303)))
        self.assertEqual(await database.get_managed_admin_ids(), [303])

        self.assertTrue(await database.remove_managed_admin(303))
        self.assertFalse(await database.remove_managed_admin(303))
        self.assertEqual(await database.get_admin_ids(), [101, 202])

    def test_price_uses_riel_symbol(self) -> None:
        with patch.object(config, "CURRENCY_SYMBOL", "៛"):
            self.assertEqual(config.format_price(4000), "4,000៛")

    async def test_vercel_requires_persistent_database(self) -> None:
        with (
            patch.object(vercel_api, "_db_initialized", False),
            patch.object(vercel_api, "SUPER_ADMIN_IDS", [101]),
            patch.object(vercel_api, "DATABASE_URL", ""),
            patch.dict(os.environ, {"VERCEL": "1"}),
        ):
            with self.assertRaises(HTTPException) as error:
                await vercel_api._ensure_db()

        self.assertEqual(error.exception.status_code, 500)

    async def test_set_webhook_initializes_fresh_database(self) -> None:
        fresh_db_path = os.path.join(self.temp_dir.name, "fresh_webhook.db")
        fake_bot = SimpleNamespace(
            set_webhook=AsyncMock(),
            session=SimpleNamespace(close=AsyncMock()),
        )
        fake_request = SimpleNamespace(
            headers={"x-forwarded-host": "example.vercel.app", "x-forwarded-proto": "https"}
        )

        with (
            patch.object(database, "DB_PATH", fresh_db_path),
            patch.object(vercel_api, "_db_initialized", False),
            patch.object(vercel_api, "SUPER_ADMIN_IDS", [101]),
            patch.object(vercel_api, "CRON_SECRET", "test-cron"),
            patch.object(vercel_api, "WEBHOOK_SECRET", "test-webhook"),
            patch.object(vercel_api, "BOT_TOKEN", "123:test-token"),
            patch.object(vercel_api, "Bot", return_value=fake_bot),
        ):
            result = await vercel_api.register_webhook(fake_request, secret="test-cron")

        self.assertEqual(
            result,
            {"ok": True, "webhook_url": "https://example.vercel.app/api/webhook"},
        )
        fake_bot.set_webhook.assert_awaited_once()
        fake_bot.session.close.assert_awaited_once()

    def test_normalize_pg_dsn(self) -> None:
        self.assertEqual(
            database._normalize_pg_dsn("psql 'postgresql://u:p@h/db?sslmode=require'"),
            "postgresql://u:p@h/db?sslmode=require",
        )
        self.assertEqual(
            database._normalize_pg_dsn('DATABASE_URL="postgres://u:p@h/db"'),
            "postgresql://u:p@h/db",
        )
        self.assertEqual(
            database._normalize_pg_dsn("  'postgresql://u:p@h/db'  "),
            "postgresql://u:p@h/db",
        )

    async def test_checkchannel_reports_bot_and_channel_status(self) -> None:
        msg = SimpleNamespace(from_user=SimpleNamespace(id=101), answer=AsyncMock())
        fake_bot = SimpleNamespace(
            get_me=AsyncMock(return_value=SimpleNamespace(id=999, username="my_new_bot")),
            get_chat=AsyncMock(return_value=SimpleNamespace(title="My VIP Channel")),
            get_chat_member=AsyncMock(
                return_value=SimpleNamespace(
                    status="administrator",
                    can_invite_users=True,
                    can_restrict_members=True,
                )
            ),
        )
        with (
            patch.object(admin_handlers, "SUPER_ADMIN_IDS", [101]),
            patch.object(admin_handlers, "CHANNEL_ID", -1001234567890),
        ):
            await cmd_checkchannel(msg, fake_bot)

        reply = msg.answer.await_args.args[0]
        self.assertIn("@my_new_bot", reply)
        self.assertIn("My VIP Channel", reply)
        self.assertIn("-1001234567890", reply)
        self.assertIn("Invite Users via Link: ✅", reply)

    async def test_checkchannel_reports_chat_not_found(self) -> None:
        msg = SimpleNamespace(from_user=SimpleNamespace(id=101), answer=AsyncMock())
        fake_bot = SimpleNamespace(
            get_me=AsyncMock(return_value=SimpleNamespace(id=999, username="my_new_bot")),
            get_chat=AsyncMock(side_effect=RuntimeError("Bad Request: chat not found")),
        )
        with (
            patch.object(admin_handlers, "SUPER_ADMIN_IDS", [101]),
            patch.object(admin_handlers, "CHANNEL_ID", -1001234567890),
        ):
            await cmd_checkchannel(msg, fake_bot)

        reply = msg.answer.await_args.args[0]
        self.assertIn("@my_new_bot", reply)
        self.assertIn("-1001234567890", reply)
        self.assertIn("chat not found", reply)


if __name__ == "__main__":
    unittest.main()
