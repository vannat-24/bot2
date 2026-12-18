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

    def test_plan_prices_and_khqr_images(self) -> None:
        self.assertEqual(config.format_price(config.PLANS["1m"]["price"]), "1.25$")
        self.assertEqual(config.format_price(config.PLANS["3m"]["price"]), "3$")
        self.assertEqual(config.PLANS["1m"]["days"], 30)
        self.assertEqual(config.PLANS["3m"]["days"], 90)

        khqr_1m = config.get_khqr_image_path("1m")
        khqr_3m = config.get_khqr_image_path("3m")
        self.assertIsNotNone(khqr_1m)
        self.assertIsNotNone(khqr_3m)
        self.assertEqual(khqr_1m.name, "khqr_1m.jpg")
        self.assertEqual(khqr_3m.name, "khqr_3m.jpg")

    async def test_select_plan_sends_plan_specific_khqr_photo(self) -> None:
        for plan_code, expected_price, expected_filename in (
            ("1m", "1.25$", "khqr_1m.jpg"),
            ("3m", "3$", "khqr_3m.jpg"),
        ):
            message = SimpleNamespace(
                answer_photo=AsyncMock(),
                answer=AsyncMock(),
            )
            callback = SimpleNamespace(
                data=f"pay_plan:{plan_code}",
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

            state.update_data.assert_awaited_once_with(plan=plan_code)
            state.set_state.assert_awaited_once_with(
                user_handlers.PaymentState.waiting_for_screenshot
            )
            message.answer_photo.assert_awaited_once()
            kwargs = message.answer_photo.await_args.kwargs
            self.assertIsInstance(kwargs["photo"], FSInputFile)
            self.assertEqual(Path(kwargs["photo"].path).name, expected_filename)
            self.assertIn(expected_price, kwargs["caption"])
            self.assertIn("KHQR", kwargs["caption"])
            callback.answer.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
