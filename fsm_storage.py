from typing import Any
from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StorageKey

from database import get_fsm_record, set_fsm_data_record, set_fsm_state_record


def _format_key(key: StorageKey) -> str:
    return f"{key.bot_id}:{key.chat_id}:{key.user_id}:{key.destiny}"


class DatabaseStorage(BaseStorage):
    """Persistent FSM storage backed by Postgres or SQLite for serverless webhooks."""

    async def set_state(self, key: StorageKey, state: str | State | None = None) -> None:
        state_str = state.state if isinstance(state, State) else state
        await set_fsm_state_record(_format_key(key), state_str)

    async def get_state(self, key: StorageKey) -> str | None:
        state_str, _ = await get_fsm_record(_format_key(key))
        return state_str

    async def set_data(self, key: StorageKey, data: dict[str, Any]) -> None:
        await set_fsm_data_record(_format_key(key), data)

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        _, data = await get_fsm_record(_format_key(key))
        return data

    async def close(self) -> None:
        return None
