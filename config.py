import os
from pathlib import Path
from typing import TypedDict
from dotenv import load_dotenv

load_dotenv()

BASE_DIR: Path = Path(__file__).resolve().parent
DEFAULT_KHQR_PATH: Path = BASE_DIR / "assets" / "khqr.png"


def _parse_ids(value: str) -> list[int]:
    return [
        int(item.strip())
        for item in value.split(",")
        if item.strip().lstrip("-").isdigit()
    ]


def _parse_int(value: str | None, default: int) -> int:
    cleaned = (value or "").strip()
    if cleaned.lstrip("-").isdigit():
        return int(cleaned)
    return default


def _parse_float(value: str | None, default: float) -> float:
    cleaned = (value or "").strip()
    if not cleaned:
        return default
    try:
        return float(cleaned)
    except ValueError:
        return default


BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
BOT_NAME: str = os.getenv("BOT_NAME", "Khmer Movie").strip()
BOT_USERNAME: str = os.getenv("BOT_USERNAME", "").strip().lstrip("@")
CHANNEL_ID: int = _parse_int(os.getenv("CHANNEL_ID"), 0)
ADMIN_IDS: list[int] = _parse_ids(os.getenv("ADMIN_IDS", ""))
SUPER_ADMIN_IDS: list[int] = _parse_ids(os.getenv("SUPER_ADMIN_IDS", ""))
DB_PATH: str = os.getenv("DB_PATH", "khmer_movie_bot.db").strip()
DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()

WEBHOOK_SECRET: str = os.getenv("WEBHOOK_SECRET", "").strip()
CRON_SECRET: str = os.getenv("CRON_SECRET", "").strip()
WEBAPP_URL: str = os.getenv("WEBAPP_URL", "").strip()

ADMIN_CONTACT: str = os.getenv("ADMIN_CONTACT", "@admin").strip()
ACLEDA_INFO: str = os.getenv("ACLEDA_INFO", "").strip()
ACLEDA_LINK: str = os.getenv("ACLEDA_LINK", "").strip()
ABA_INFO: str = os.getenv("ABA_INFO", "").strip()
WING_INFO: str = os.getenv("WING_INFO", "").strip()
KHQR_IMAGE_PATH: str = os.getenv("KHQR_IMAGE_PATH", "").strip()
CURRENCY_SYMBOL: str = os.getenv("CURRENCY_SYMBOL", "$").strip() or "$"
MONTHLY_PRICE: float = _parse_float(
    os.getenv("MONTHLY_PRICE_USD") or os.getenv("MONTHLY_PRICE_RIEL"), 1.25
)
THREE_MONTH_PRICE: float = _parse_float(os.getenv("THREE_MONTH_PRICE_USD"), 3.0)


class Plan(TypedDict):
    label: str
    days: int
    price: float


PLANS: dict[str, Plan] = {
    "1m": {
        "label": "១ ខែ (30 ថ្ងៃ)",
        "days": 30,
        "price": MONTHLY_PRICE,
    },
    "3m": {
        "label": "៣ ខែ (90 ថ្ងៃ)",
        "days": 90,
        "price": THREE_MONTH_PRICE,
    },
}


def format_price(amount: int | float) -> str:
    if float(amount).is_integer():
        return f"{amount:,.0f}{CURRENCY_SYMBOL}"
    formatted = f"{amount:,.2f}".rstrip("0").rstrip(".")
    return f"{formatted}{CURRENCY_SYMBOL}"


def get_khqr_image_path(plan_code: str | None = None) -> Path | None:
    """Return the configured local KHQR image path for a plan if the file exists."""
    if plan_code:
        for ext in ("jpg", "jpeg", "png"):
            plan_path = BASE_DIR / "assets" / f"khqr_{plan_code}.{ext}"
            if plan_path.is_file():
                return plan_path
    if KHQR_IMAGE_PATH:
        candidate = Path(KHQR_IMAGE_PATH)
        if not candidate.is_absolute():
            candidate = BASE_DIR / candidate
        return candidate if candidate.is_file() else None
    return DEFAULT_KHQR_PATH if DEFAULT_KHQR_PATH.is_file() else None
