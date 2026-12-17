import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import config
import database
import api.index as vercel_api
from fastapi import HTTPException
from handlers.admin import AdminFilter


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


if __name__ == "__main__":
    unittest.main()
