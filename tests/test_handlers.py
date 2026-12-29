"""Unit tests for aiogram 3 command and photo handlers with mocked client/messages."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.filters import CommandObject

from bot.config import Settings
from bot.handlers import build_router


def _make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "telegram_bot_token": "123:test",
        "hotapi_api_key": "hk_live_test",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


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
    return SimpleNamespace(
        from_user=SimpleNamespace(id=user_id),
        chat=SimpleNamespace(id=chat_id),
        message_id=msg_id,
        answer=AsyncMock(return_value=status_msg),
        answer_video=AsyncMock(),
        answer_photo=AsyncMock(),
        _status_msg=status_msg,
        **extra,
    )


def _get_handler(router: object, name: str):
    for observer in (router.message,):  # type: ignore[attr-defined]
        for handler in observer.handlers:
            if handler.callback.__name__ == name:
                return handler.callback
    raise KeyError(f"Handler {name!r} not found")


async def test_video_handler_submits_polls_and_replies() -> None:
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
    router = build_router(client, _make_settings())
    handler = _get_handler(router, "cmd_video")
    msg = _make_message()

    await handler(msg, CommandObject(prefix="/", command="video", args="red silk in moonlight"))

    client.submit_text_to_video.assert_awaited_once()
    call_kwargs = client.submit_text_to_video.call_args.kwargs
    assert call_kwargs["idempotency_key"] == "tg_100_7_t2v"
    msg.answer_video.assert_awaited_once()
    msg._status_msg.delete.assert_awaited_once()


async def test_image_handler_submits_polls_and_replies() -> None:
    client = SimpleNamespace(
        submit_text_to_image=AsyncMock(return_value={"id": "task_img", "status": "queued"}),
        wait_for_task=AsyncMock(
            return_value={
                "id": "task_img",
                "status": "succeeded",
                "estimated_credits_cost": 60,
                "output": {"assets": [{"type": "image", "url": "https://cdn.hotapi.ai/i.png"}]},
            }
        ),
        download_bytes=AsyncMock(return_value=b"png-bytes"),
    )
    router = build_router(client, _make_settings())
    handler = _get_handler(router, "cmd_image")
    msg = _make_message()

    await handler(msg, CommandObject(prefix="/", command="image", args="alpine lake at dawn"))

    client.submit_text_to_image.assert_awaited_once()
    msg.answer_photo.assert_awaited_once()
    msg._status_msg.delete.assert_awaited_once()


async def test_photo_handler_uploads_and_runs_i2v() -> None:
    client = SimpleNamespace(
        upload_image=AsyncMock(return_value="https://cdn.hotapi.ai/uploads/ref.jpg"),
        submit_image_to_video=AsyncMock(return_value={"id": "task_i2v", "status": "queued"}),
        wait_for_task=AsyncMock(
            return_value={
                "id": "task_i2v",
                "status": "succeeded",
                "output": {"assets": [{"type": "video", "url": "https://cdn.hotapi.ai/i2v.mp4"}]},
            }
        ),
        download_bytes=AsyncMock(return_value=b"i2v-mp4-bytes"),
    )
    bot = SimpleNamespace(
        download=AsyncMock(side_effect=lambda _file, destination: destination.write(b"jpg"))
    )
    photo = SimpleNamespace(file_unique_id="abc123")
    msg = _make_message(photo=[photo], caption="/i2v gentle breeze", bot=bot)
    router = build_router(client, _make_settings())
    handler = _get_handler(router, "handle_image_to_video")

    await handler(msg)

    client.upload_image.assert_awaited_once()
    client.submit_image_to_video.assert_awaited_once()
    assert client.submit_image_to_video.call_args.args[1] == "https://cdn.hotapi.ai/uploads/ref.jpg"
    assert client.submit_image_to_video.call_args.args[2] == "gentle breeze"
    msg.answer_video.assert_awaited_once()


async def test_allowlist_blocks_unauthorized_users() -> None:
    client = SimpleNamespace(get_balance=AsyncMock())
    router = build_router(client, _make_settings(allowed_user_ids=frozenset({999})))
    handler = _get_handler(router, "cmd_balance")
    msg = _make_message(user_id=42)

    await handler(msg)

    client.get_balance.assert_not_awaited()
    msg.answer.assert_awaited_once_with("Access restricted to allowed users.")
