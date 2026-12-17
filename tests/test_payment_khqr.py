import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.types import FSInputFile

import config
from handlers import user as user_handlers


class PaymentKhqrTests(unittest.IsolatedAsyncioTestCase):
    def test_default_khqr_image_exists(self) -> None:
        khqr_path = config.get_khqr_image_path()
        self.assertIsNotNone(khqr_path)
        self.assertTrue(khqr_path.is_file())
        self.assertEqual(khqr_path.name, "khqr.png")

    def test_custom_khqr_image_path_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            custom_file = Path(tmpdir) / "custom_qr.png"
            custom_file.write_bytes(b"png")
            with patch.object(config, "KHQR_IMAGE_PATH", str(custom_file)):
                self.assertEqual(config.get_khqr_image_path(), custom_file)

            with patch.object(
                config, "KHQR_IMAGE_PATH", os.path.join(tmpdir, "missing.png")
            ):
                self.assertIsNone(config.get_khqr_image_path())

    async def test_select_plan_sends_local_khqr_photo(self) -> None:
        message = SimpleNamespace(
            answer_photo=AsyncMock(),
            answer=AsyncMock(),
        )
        callback = SimpleNamespace(
            data="pay_plan:1m",
            message=message,
            answer=AsyncMock(),
        )
        state = SimpleNamespace(
            update_data=AsyncMock(),
            set_state=AsyncMock(),
        )

        with (
            patch.object(user_handlers, "ACLEDA_INFO", ""),
            patch.object(user_handlers, "ACLEDA_LINK", ""),
            patch.object(user_handlers, "ABA_INFO", ""),
            patch.object(user_handlers, "WING_INFO", ""),
        ):
            await user_handlers.cb_select_plan(callback, state)

        state.update_data.assert_awaited_once_with(plan="1m")
        state.set_state.assert_awaited_once_with(
            user_handlers.PaymentState.waiting_for_screenshot
        )
        message.answer_photo.assert_awaited_once()
        kwargs = message.answer_photo.await_args.kwargs
        self.assertIsInstance(kwargs["photo"], FSInputFile)
        self.assertIn("4,000៛", kwargs["caption"])
        self.assertIn("KHQR", kwargs["caption"])
        callback.answer.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
