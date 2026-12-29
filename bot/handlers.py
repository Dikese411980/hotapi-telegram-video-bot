"""aiogram 3 command and media handlers for the HotAPI Telegram bot."""

from __future__ import annotations

import io
import logging
from typing import Any

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile, Message

from bot.config import Settings
from bot.hotapi_client import (
    AuthenticationError,
    HotAPIClient,
    HotAPIError,
    InsufficientCreditsError,
    RateLimitError,
    TaskFailedError,
    TaskTimeoutError,
    extract_asset_url,
)
from bot.models import IMAGE_MODELS, VIDEO_MODELS

logger = logging.getLogger(__name__)

# Lightweight in-memory per-user model selections (resets on restart).
_user_video_models: dict[int, str] = {}
_user_image_models: dict[int, str] = {}


def _is_allowed(message: Message, settings: Settings) -> bool:
    if not settings.allowed_user_ids:
        return True
    user = message.from_user
    return user is not None and user.id in settings.allowed_user_ids


def _get_video_model(user_id: int | None, settings: Settings) -> str:
    if user_id is not None and user_id in _user_video_models:
        return _user_video_models[user_id]
    return settings.default_video_model


def _get_image_model(user_id: int | None, settings: Settings) -> str:
    if user_id is not None and user_id in _user_image_models:
        return _user_image_models[user_id]
    return settings.default_image_model


def _idempotency_key(message: Message, action: str) -> str:
    return f"tg_{message.chat.id}_{message.message_id}_{action}"


def _format_error(exc: Exception) -> str:
    if isinstance(exc, InsufficientCreditsError):
        return (
            "Insufficient HotAPI credits. Top up your balance at "
            "https://hotapi.ai/dashboard/billing?ref=TG_STARTER"
        )
    if isinstance(exc, AuthenticationError):
        return "HotAPI authentication failed. Check HOTAPI_API_KEY."
    if isinstance(exc, RateLimitError):
        retry = f" (retry after {exc.retry_after:.0f}s)" if exc.retry_after else ""
        return f"Rate limit reached on HotAPI{retry}. Please try again shortly."
    if isinstance(exc, TaskFailedError):
        return f"Generation failed (credits refunded automatically): {exc}"
    if isinstance(exc, TaskTimeoutError):
        return f"Timed out waiting for task completion: {exc}"
    if isinstance(exc, HotAPIError):
        return f"HotAPI error: {exc}"
    logger.exception("Unexpected error while handling Telegram request")
    return "Unexpected error while processing your request. Please try again."


async def _send_generated_video(
    message: Message,
    client: HotAPIClient,
    task: dict[str, Any],
    caption: str,
) -> None:
    asset_url = extract_asset_url(task, media_kind="video")
    if not asset_url:
        await message.answer("Task succeeded, but no video URL was returned.")
        return
    try:
        video_bytes = await client.download_bytes(asset_url)
        video_file = BufferedInputFile(video_bytes, filename=f"{task['id']}.mp4")
        await message.answer_video(video=video_file, caption=caption)
    except Exception:
        logger.warning("Falling back to direct video link for task %s", task.get("id"))
        await message.answer(f"{caption}\n{asset_url}")


async def _send_generated_image(
    message: Message,
    client: HotAPIClient,
    task: dict[str, Any],
    caption: str,
) -> None:
    asset_url = extract_asset_url(task, media_kind="image")
    if not asset_url:
        await message.answer("Task succeeded, but no image URL was returned.")
        return
    try:
        image_bytes = await client.download_bytes(asset_url)
        image_file = BufferedInputFile(image_bytes, filename=f"{task['id']}.png")
        await message.answer_photo(photo=image_file, caption=caption)
    except Exception:
        logger.warning("Falling back to direct image link for task %s", task.get("id"))
        await message.answer(f"{caption}\n{asset_url}")


def _format_help(settings: Settings) -> str:
    return (
        "HotAPI AI Video & Image Bot\n\n"
        "Commands:\n"
        "/video <prompt> — Generate a video from text\n"
        "/image <prompt> — Generate an image from text\n"
        "Send a photo with a caption — Animate it (image-to-video)\n"
        "/models — List supported video & image models\n"
        "/model <slug> — Switch your active video or image model\n"
        "/balance — Check remaining HotAPI credit balance\n\n"
        f"Defaults: video={settings.default_video_model}, "
        f"image={settings.default_image_model}\n"
        "Powered by HotAPI (https://hotapi.ai/?ref=TG_STARTER) — "
        "100% auto-refund on failed tasks."
    )


def build_router(client: HotAPIClient, settings: Settings) -> Router:
    """Create and configure an aiogram Router bound to `client` and `settings`."""
    router = Router(name="hotapi")

    @router.message(Command("start", "help"))
    async def cmd_start(message: Message) -> None:
        if not _is_allowed(message, settings):
            await message.answer("Access restricted to allowed users.")
            return
        await message.answer(_format_help(settings))

    @router.message(Command("models"))
    async def cmd_models(message: Message) -> None:
        if not _is_allowed(message, settings):
            await message.answer("Access restricted to allowed users.")
            return
        user_id = message.from_user.id if message.from_user else None
        active_video = _get_video_model(user_id, settings)
        active_image = _get_image_model(user_id, settings)

        lines = ["Video models (T2V & I2V):"]
        for slug, spec in VIDEO_MODELS.items():
            marker = " [active]" if slug == active_video else ""
            lines.append(f"- {slug}{marker}: {spec.summary}")

        lines.append("\nImage models (T2I):")
        for slug, spec in IMAGE_MODELS.items():
            marker = " [active]" if slug == active_image else ""
            lines.append(f"- {slug}{marker}: {spec.summary}")

        lines.append("\nSwitch with: /model <slug>")
        await message.answer("\n".join(lines))

    @router.message(Command("model"))
    async def cmd_set_model(message: Message, command: CommandObject) -> None:
        if not _is_allowed(message, settings):
            await message.answer("Access restricted to allowed users.")
            return
        slug = (command.args or "").strip()
        user_id = message.from_user.id if message.from_user else None
        if not slug or user_id is None:
            await message.answer("Usage: /model <slug>\nSee /models for valid slugs.")
            return
        if slug in VIDEO_MODELS:
            _user_video_models[user_id] = slug
            await message.answer(f"Active video model set to: {slug}")
            return
        if slug in IMAGE_MODELS:
            _user_image_models[user_id] = slug
            await message.answer(f"Active image model set to: {slug}")
            return
        await message.answer(f"Unknown model slug: {slug}\nUse /models to view valid slugs.")

    @router.message(Command("balance"))
    async def cmd_balance(message: Message) -> None:
        if not _is_allowed(message, settings):
            await message.answer("Access restricted to allowed users.")
            return
        try:
            data = await client.get_balance()
        except Exception as exc:
            await message.answer(_format_error(exc))
            return

        credits = data.get("remaining_credits", "?")
        usd = data.get("remaining_usd", "?")
        status = data.get("status", "unknown")
        await message.answer(
            f"HotAPI Balance ({status})\n"
            f"Remaining: {credits} credits (${usd})\n"
            "Top up: https://hotapi.ai/dashboard/billing?ref=TG_STARTER"
        )

    @router.message(Command("video"))
    async def cmd_video(message: Message, command: CommandObject) -> None:
        if not _is_allowed(message, settings):
            await message.answer("Access restricted to allowed users.")
            return
        prompt = (command.args or "").strip()
        if not prompt:
            await message.answer("Usage: /video <prompt>")
            return

        user_id = message.from_user.id if message.from_user else None
        model = _get_video_model(user_id, settings)
        status_msg = await message.answer(f"Submitting text-to-video task ({model})...")

        try:
            created = await client.submit_text_to_video(
                model,
                prompt,
                duration_seconds=settings.default_video_duration,
                resolution=settings.default_video_resolution,
                ratio=settings.default_video_ratio,
                generate_audio=settings.default_generate_audio,
                idempotency_key=_idempotency_key(message, "t2v"),
            )
            task_id = created["id"]
            await status_msg.edit_text(f"Generating video... (task: {task_id})")
            finished = await client.wait_for_task(task_id, initial_task=created)
            cost = finished.get("actual_credits_cost") or finished.get("estimated_credits_cost")
            cost_text = f" | {cost} credits" if cost is not None else ""
            await _send_generated_video(message, client, finished, f"{model}{cost_text}")
            await status_msg.delete()
        except Exception as exc:
            await status_msg.edit_text(_format_error(exc))

    @router.message(Command("image"))
    async def cmd_image(message: Message, command: CommandObject) -> None:
        if not _is_allowed(message, settings):
            await message.answer("Access restricted to allowed users.")
            return
        prompt = (command.args or "").strip()
        if not prompt:
            await message.answer("Usage: /image <prompt>")
            return

        user_id = message.from_user.id if message.from_user else None
        model = _get_image_model(user_id, settings)
        status_msg = await message.answer(f"Submitting text-to-image task ({model})...")

        try:
            created = await client.submit_text_to_image(
                model,
                prompt,
                size=settings.default_image_size,
                idempotency_key=_idempotency_key(message, "t2i"),
            )
            task_id = created["id"]
            await status_msg.edit_text(f"Generating image... (task: {task_id})")
            finished = await client.wait_for_task(task_id, initial_task=created)
            cost = finished.get("actual_credits_cost") or finished.get("estimated_credits_cost")
            cost_text = f" | {cost} credits" if cost is not None else ""
            await _send_generated_image(message, client, finished, f"{model}{cost_text}")
            await status_msg.delete()
        except Exception as exc:
            await status_msg.edit_text(_format_error(exc))

    @router.message(F.photo)
    async def handle_image_to_video(message: Message) -> None:
        if not _is_allowed(message, settings):
            await message.answer("Access restricted to allowed users.")
            return
        if not message.photo or message.bot is None:
            return

        prompt = (message.caption or "").strip()
        # Strip optional leading /i2v command from photo captions.
        if prompt.startswith("/i2v"):
            prompt = prompt[4:].strip()

        user_id = message.from_user.id if message.from_user else None
        model = _get_video_model(user_id, settings)
        status_msg = await message.answer(f"Uploading photo and queuing {model}...")

        try:
            largest_photo = message.photo[-1]
            buffer = io.BytesIO()
            await message.bot.download(largest_photo, destination=buffer)
            image_url = await client.upload_image(
                buffer.getvalue(),
                filename=f"tg_{largest_photo.file_unique_id}.jpg",
                content_type="image/jpeg",
            )
            created = await client.submit_image_to_video(
                model,
                image_url,
                prompt,
                duration_seconds=settings.default_video_duration,
                resolution=settings.default_video_resolution,
                generate_audio=settings.default_generate_audio,
                idempotency_key=_idempotency_key(message, "i2v"),
            )
            task_id = created["id"]
            await status_msg.edit_text(f"Animating image... (task: {task_id})")
            finished = await client.wait_for_task(task_id, initial_task=created)
            cost = finished.get("actual_credits_cost") or finished.get("estimated_credits_cost")
            cost_text = f" | {cost} credits" if cost is not None else ""
            await _send_generated_video(message, client, finished, f"{model} (I2V){cost_text}")
            await status_msg.delete()
        except Exception as exc:
            await status_msg.edit_text(_format_error(exc))

    return router
