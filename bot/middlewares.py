"""aiogram 3 middleware for allowlist access control, i18n, and per-user concurrency."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.i18n import normalize_lang, t
from bot.states import GenerationFlow


class UserTaskGuard:
    """Tracks per-user `asyncio.Lock` instances to prevent overlapping paid jobs."""

    def __init__(self) -> None:
        self._locks: dict[int, asyncio.Lock] = {}

    def lock_for(self, user_id: int) -> asyncio.Lock:
        lock = self._locks.get(user_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[user_id] = lock
        return lock

    def is_busy(self, user_id: int) -> bool:
        lock = self._locks.get(user_id)
        return lock.locked() if lock is not None else False


def _extract_user_id(event: TelegramObject) -> int | None:
    user = getattr(event, "from_user", None)
    user_id = getattr(user, "id", None)
    return int(user_id) if isinstance(user_id, int) else None


def _is_generation_message(message: Message, state_name: str | None) -> bool:
    """Return True when a message will immediately submit a paid generation task."""
    if message.photo:
        return True
    text = (message.text or "").strip()
    if not text:
        return False
    if text.startswith("/"):
        parts = text.split(maxsplit=1)
        cmd = parts[0].split("@", maxsplit=1)[0].lower()
        has_args = len(parts) > 1 and bool(parts[1].strip())
        return cmd in {"/video", "/image"} and has_args
    return state_name == GenerationFlow.waiting_prompt.state


async def _reject_access(event: TelegramObject, lang: str) -> None:
    msg = t("access_denied", lang)
    if isinstance(event, CallbackQuery):
        await event.answer(msg, show_alert=True)
    elif isinstance(event, Message):
        await event.answer(msg)


async def _reject_busy(event: TelegramObject, lang: str) -> None:
    msg = t("busy", lang)
    if isinstance(event, CallbackQuery):
        await event.answer(msg, show_alert=True)
    elif isinstance(event, Message):
        await event.answer(msg)


class AccessAndConcurrencyMiddleware(BaseMiddleware):
    """Enforces `ALLOWED_TELEGRAM_USER_IDS`, injects `lang`, and serializes jobs per user."""

    def __init__(
        self,
        *,
        allowed_user_ids: frozenset[int] = frozenset(),
        default_lang: str = "en",
        task_guard: UserTaskGuard | None = None,
    ) -> None:
        self.allowed_user_ids = allowed_user_ids
        self.default_lang = normalize_lang(default_lang)
        self.task_guard = task_guard or UserTaskGuard()

    async def _resolve_lang(self, data: dict[str, Any]) -> str:
        state = data.get("state")
        if state is not None:
            try:
                fsm_data = await state.get_data()
            except Exception:
                fsm_data = {}
            stored_lang = fsm_data.get("lang") if isinstance(fsm_data, dict) else None
            if stored_lang:
                return normalize_lang(str(stored_lang), default=self.default_lang)
        return self.default_lang

    async def _resolve_state_name(self, data: dict[str, Any]) -> str | None:
        state = data.get("state")
        if state is None:
            return None
        try:
            current = await state.get_state()
        except Exception:
            return None
        return str(current) if current else None

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        lang = await self._resolve_lang(data)
        user_id = _extract_user_id(event)

        if self.allowed_user_ids and (user_id is None or user_id not in self.allowed_user_ids):
            await _reject_access(event, lang)
            return None

        data["lang"] = lang
        data["task_guard"] = self.task_guard

        if isinstance(event, Message) and user_id is not None:
            state_name = await self._resolve_state_name(data)
            if _is_generation_message(event, state_name):
                lock = self.task_guard.lock_for(user_id)
                if lock.locked():
                    await _reject_busy(event, lang)
                    return None
                async with lock:
                    return await handler(event, data)

        return await handler(event, data)
