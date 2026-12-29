"""Unit tests for aiogram 3 FSM wizard, callbacks, shortcuts, quota, and heartbeat."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.filters import CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

from bot.config import Settings
from bot.handlers import build_router, get_bot_commands
from bot.hotapi_client import TaskFailedError
from bot.i18n import t
from bot.keyboards import (
    MenuCB,
    ModelCB,
    OptCB,
    image_options_kb,
    main_menu_kb,
    model_picker_kb,
    video_options_kb,
)
from bot.models import IMAGE_MODELS, VIDEO_MODELS
from bot.quota import SQLiteQuotaStore
from bot.states import GenerationFlow


def _make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "telegram_bot_token": "123:test",
        "hotapi_api_key": "hk_live_test",
        "chat_action_interval_seconds": 1.0,
        "status_update_interval_seconds": 1.0,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _make_fsm(storage: MemoryStorage, user_id: int = 42, chat_id: int = 100) -> FSMContext:
    return FSMContext(
        storage=storage,
        key=StorageKey(bot_id=1, chat_id=chat_id, user_id=user_id),
    )


def _make_message(
    *,
    user_id: int = 42,
    chat_id: int = 100,
    msg_id: int = 7,
    **extra: object,
) -> SimpleNamespace:
    status_msg = SimpleNamespace(
        edit_text=AsyncMock(),
        delete=AsyncMock(),
    )
    bot = extra.pop("bot", None) or SimpleNamespace(
        send_chat_action=AsyncMock(),
        download=AsyncMock(side_effect=lambda _file, destination: destination.write(b"jpg")),
    )
    return SimpleNamespace(
        from_user=SimpleNamespace(id=user_id),
        chat=SimpleNamespace(id=chat_id),
        message_id=msg_id,
        bot=bot,
        answer=AsyncMock(return_value=status_msg),
        answer_video=AsyncMock(),
        answer_photo=AsyncMock(),
        edit_text=AsyncMock(),
        _status_msg=status_msg,
        **extra,
    )


def _make_callback(msg: SimpleNamespace, user_id: int = 42) -> SimpleNamespace:
    return SimpleNamespace(
        from_user=SimpleNamespace(id=user_id),
        message=msg,
        answer=AsyncMock(),
    )


def _get_handler(router: object, name: str):
    for observer in (router.message, router.callback_query):  # type: ignore[attr-defined]
        for handler in observer.handlers:
            if handler.callback.__name__ == name:
                return handler.callback
    raise KeyError(f"Handler {name!r} not found")


def test_callback_data_fits_telegram_64_byte_limit() -> None:
    kb_list = [
        main_menu_kb("en"),
        main_menu_kb("ru"),
        model_picker_kb("t2v", "seedance-2.6-flash-spicy", "en"),
        model_picker_kb("t2i", "seedream-5.5-spicy", "ru"),
        video_options_kb(
            VIDEO_MODELS["happywan-spicy"],
            mode="t2v",
            resolution="1080p",
            duration=-1,
            ratio="16:9",
            generate_audio=False,
            lang="ru",
        ),
        image_options_kb(
            IMAGE_MODELS["seedream-5.5-spicy"],
            size="4K",
            aspect_ratio="16:9",
            lang="en",
        ),
    ]
    for markup in kb_list:
        for row in markup.inline_keyboard:
            for btn in row:
                assert btn.callback_data is not None
                assert len(btn.callback_data.encode("utf-8")) <= 64
    assert OptCB.unpack(OptCB(key="ratio", value="16:9").pack()).value == "16:9"


def test_bot_commands_localized() -> None:
    en_cmds = get_bot_commands("en")
    ru_cmds = get_bot_commands("ru")
    assert [c.command for c in en_cmds] == ["start", "video", "image", "balance", "cancel"]
    assert [c.command for c in ru_cmds] == ["start", "video", "image", "balance", "cancel"]
    assert en_cmds[0].description != ru_cmds[0].description


async def test_video_shortcut_submits_polls_and_sends_heartbeat() -> None:
    client = SimpleNamespace(
        submit_text_to_video=AsyncMock(return_value={"id": "task_vid", "status": "queued"}),
        wait_for_task=AsyncMock(
            return_value={
                "id": "task_vid",
                "status": "succeeded",
                "actual_credits_cost": 400,
                "output": {"assets": [{"type": "video", "url": "https://cdn.hotapi.ai/v.mp4"}]},
            }
        ),
        download_bytes=AsyncMock(return_value=b"mp4-bytes"),
    )
    storage = MemoryStorage()
    state = _make_fsm(storage)
    router = build_router(client, _make_settings())
    handler = _get_handler(router, "cmd_video")
    msg = _make_message()

    await handler(
        msg,
        CommandObject(prefix="/", command="video", args="red silk in moonlight"),
        state,
    )

    client.submit_text_to_video.assert_awaited_once()
    call_kwargs = client.submit_text_to_video.call_args.kwargs
    assert call_kwargs["idempotency_key"] == "tg_100_7_t2v"
    msg.answer_video.assert_awaited_once()
    msg._status_msg.delete.assert_awaited_once()


async def test_fsm_wizard_flow_with_language_toggle_and_options() -> None:
    client = SimpleNamespace(
        submit_text_to_video=AsyncMock(return_value={"id": "task_wiz", "status": "queued"}),
        wait_for_task=AsyncMock(
            return_value={
                "id": "task_wiz",
                "status": "succeeded",
                "output": {"assets": [{"type": "video", "url": "https://cdn.hotapi.ai/w.mp4"}]},
            }
        ),
        download_bytes=AsyncMock(return_value=b"mp4"),
    )
    storage = MemoryStorage()
    state = _make_fsm(storage)
    router = build_router(client, _make_settings())

    on_menu = _get_handler(router, "on_menu_action")
    on_model = _get_handler(router, "on_model_selected")
    on_opt = _get_handler(router, "on_option_changed")
    on_prompt = _get_handler(router, "handle_prompt_text")
    cmd_cancel = _get_handler(router, "cmd_cancel")

    msg = AsyncMock(spec=Message)
    msg.from_user = SimpleNamespace(id=42)
    msg.chat = SimpleNamespace(id=100)
    msg.message_id = 11
    msg.bot = SimpleNamespace(send_chat_action=AsyncMock())
    status_msg = SimpleNamespace(edit_text=AsyncMock(), delete=AsyncMock())
    msg.answer = AsyncMock(return_value=status_msg)
    msg.answer_video = AsyncMock()
    msg.edit_text = AsyncMock()

    # Toggle EN -> RU
    await on_menu(_make_callback(msg), MenuCB(action="lang"), state, lang="en")
    assert (await state.get_data())["lang"] == "ru"

    # Choose T2V mode -> choosing_model
    await on_menu(_make_callback(msg), MenuCB(action="t2v"), state, lang="ru")
    assert await state.get_state() == GenerationFlow.choosing_model.state

    # Choose HappyWan -> configuring_options
    await on_model(_make_callback(msg), ModelCB(mode="t2v", model="hw"), state, lang="ru")
    assert await state.get_state() == GenerationFlow.configuring_options.state
    assert (await state.get_data())["video_model"] == "happywan-spicy"

    # Toggle resolution & audio off
    await on_opt(_make_callback(msg), OptCB(key="res", value="1080p"), state, lang="ru")
    await on_opt(_make_callback(msg), OptCB(key="audio", value="0"), state, lang="ru")
    data = await state.get_data()
    assert data["video_resolution"] == "1080p"
    assert data["generate_audio"] is False

    # Cancel clears state while preserving preferences
    await cmd_cancel(msg, state, lang="ru")
    assert await state.get_state() is None
    assert (await state.get_data())["video_model"] == "happywan-spicy"

    # Advance to waiting_prompt and send text
    await on_opt(_make_callback(msg), OptCB(key="next", value="t2v"), state, lang="ru")
    assert await state.get_state() == GenerationFlow.waiting_prompt.state

    msg.text = "golden sunrise over clouds"
    await on_prompt(msg, state, lang="ru")
    assert await state.get_state() is None
    client.submit_text_to_video.assert_awaited_once()
    args = client.submit_text_to_video.call_args.args
    kwargs = client.submit_text_to_video.call_args.kwargs
    assert args[0] == "happywan-spicy"
    assert kwargs["resolution"] == "1080p"
    assert kwargs["generate_audio"] is False
    msg.answer_video.assert_awaited_once()


async def test_photo_handler_and_quota_refund_on_failure(tmp_path: Path) -> None:
    quota = SQLiteQuotaStore(tmp_path / "q.sqlite3", initial_credits=1, daily_limit=2)
    client = SimpleNamespace(
        upload_image=AsyncMock(return_value="https://cdn.hotapi.ai/uploads/ref.jpg"),
        submit_image_to_video=AsyncMock(return_value={"id": "task_i2v", "status": "queued"}),
        wait_for_task=AsyncMock(
            side_effect=TaskFailedError({"id": "task_i2v", "status": "failed"})
        ),
    )
    storage = MemoryStorage()
    state = _make_fsm(storage)
    photo = SimpleNamespace(file_unique_id="abc123")
    msg = _make_message(photo=[photo], caption="/i2v gentle breeze")
    router = build_router(client, _make_settings(), quota=quota)
    handler = _get_handler(router, "handle_image_to_video")

    await handler(msg, state, lang="en")

    client.upload_image.assert_awaited_once()
    client.submit_image_to_video.assert_awaited_once()
    assert await quota.get_balance(42) == (1, 2)  # refunded on failure
    assert t("err_task_failed", "en", detail="").split(":")[0] in (
        msg._status_msg.edit_text.call_args_list[-1].args[0]
    )
    await quota.close()


async def test_quota_exhausted_blocks_submission(tmp_path: Path) -> None:
    quota = SQLiteQuotaStore(tmp_path / "empty.sqlite3", initial_credits=1, daily_limit=5)
    assert (await quota.check_and_reserve(42, cost=1)).allowed is True

    client = SimpleNamespace(submit_text_to_image=AsyncMock())
    storage = MemoryStorage()
    state = _make_fsm(storage)
    router = build_router(client, _make_settings(), quota=quota)
    handler = _get_handler(router, "cmd_image")
    msg = _make_message()

    await handler(msg, CommandObject(prefix="/", command="image", args="lake"), state, lang="ru")

    client.submit_text_to_image.assert_not_awaited()
    msg.answer.assert_awaited_once_with(t("quota_exceeded_credits", "ru"))
    await quota.close()
