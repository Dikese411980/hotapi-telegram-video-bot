"""Unit tests for AccessAndConcurrencyMiddleware."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Message

from bot.i18n import t
from bot.middlewares import AccessAndConcurrencyMiddleware
from bot.states import GenerationFlow


def _make_fsm(storage: MemoryStorage, user_id: int = 10, chat_id: int = 20) -> FSMContext:
    return FSMContext(
        storage=storage,
        key=StorageKey(bot_id=1, chat_id=chat_id, user_id=user_id),
    )


def _mock_message(user_id: int = 10, text: str = "/video sunset", *, photo: bool = False):
    msg = AsyncMock(spec=Message)
    msg.from_user = SimpleNamespace(id=user_id)
    msg.text = text
    msg.photo = [SimpleNamespace(file_unique_id="p1")] if photo else None
    msg.answer = AsyncMock()
    return msg


async def test_allowlist_blocks_message_and_callback() -> None:
    storage = MemoryStorage()
    mw = AccessAndConcurrencyMiddleware(allowed_user_ids=frozenset({999}), default_lang="ru")
    handler = AsyncMock()

    msg = _mock_message(user_id=10, text="/balance")
    await mw(handler, msg, {"state": _make_fsm(storage, user_id=10)})
    handler.assert_not_awaited()
    msg.answer.assert_awaited_once_with(t("access_denied", "ru"))

    cb = AsyncMock(spec=CallbackQuery)
    cb.from_user = SimpleNamespace(id=10)
    cb.answer = AsyncMock()
    await mw(handler, cb, {"state": _make_fsm(storage, user_id=10)})
    handler.assert_not_awaited()
    cb.answer.assert_awaited_once_with(t("access_denied", "ru"), show_alert=True)


async def test_per_user_concurrency_lock_blocks_parallel_generation() -> None:
    storage = MemoryStorage()
    mw = AccessAndConcurrencyMiddleware(default_lang="en")
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_handler(_event, data):
        assert data["lang"] == "en"
        started.set()
        await release.wait()
        return "ok"

    msg1 = _mock_message(user_id=10, text="/video ocean waves")
    msg2 = _mock_message(user_id=10, text="/video mountain clouds")
    cancel_msg = _mock_message(user_id=10, text="/cancel")

    task1 = asyncio.create_task(mw(slow_handler, msg1, {"state": _make_fsm(storage, user_id=10)}))
    await started.wait()

    # Second paid generation from same user is rejected immediately.
    await mw(AsyncMock(), msg2, {"state": _make_fsm(storage, user_id=10)})
    msg2.answer.assert_awaited_once_with(t("busy", "en"))

    # Non-generation command (/cancel) still passes through while locked.
    cancel_handler = AsyncMock(return_value="cancelled")
    res = await mw(cancel_handler, cancel_msg, {"state": _make_fsm(storage, user_id=10)})
    assert res == "cancelled"
    cancel_handler.assert_awaited_once()

    release.set()
    assert await task1 == "ok"


async def test_fsm_waiting_prompt_and_lang_injection() -> None:
    storage = MemoryStorage()
    state = _make_fsm(storage, user_id=55)
    await state.set_state(GenerationFlow.waiting_prompt)
    await state.update_data(lang="ru")

    mw = AccessAndConcurrencyMiddleware(default_lang="en")
    seen_lang: list[str] = []

    async def handler(_event, data):
        seen_lang.append(data["lang"])

    msg = _mock_message(user_id=55, text="neon rain in Tokyo")
    await mw(handler, msg, {"state": state})
    assert seen_lang == ["ru"]
