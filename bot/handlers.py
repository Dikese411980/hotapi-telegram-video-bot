"""aiogram 3 handlers with FSM wizard, inline keyboards, i18n, heartbeat, and quota hooks."""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import time
from typing import Any

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BotCommand, BufferedInputFile, CallbackQuery, Message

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
from bot.i18n import normalize_lang, t
from bot.keyboards import (
    MenuCB,
    ModelCB,
    OptCB,
    cancel_kb,
    image_options_kb,
    main_menu_kb,
    model_picker_kb,
    result_actions_kb,
    video_options_kb,
)
from bot.models import (
    IMAGE_MODELS,
    VIDEO_MODELS,
    get_image_model_by_short_id,
    get_video_model_by_short_id,
    model_display_name,
)
from bot.quota import QuotaStore, UnlimitedQuotaStore
from bot.states import GenerationFlow

logger = logging.getLogger(__name__)


def get_bot_commands(lang: str) -> list[BotCommand]:
    """Return localized Telegram menu commands registered on startup."""
    return [
        BotCommand(command="start", description=t("cmd_start", lang)),
        BotCommand(command="video", description=t("cmd_video", lang)),
        BotCommand(command="image", description=t("cmd_image", lang)),
        BotCommand(command="balance", description=t("cmd_balance", lang)),
        BotCommand(command="cancel", description=t("cmd_cancel", lang)),
    ]


def _effective_video_prefs(data: dict[str, Any], settings: Settings) -> dict[str, Any]:
    slug = str(data.get("video_model") or settings.default_video_model)
    if slug not in VIDEO_MODELS:
        slug = settings.default_video_model
    spec = VIDEO_MODELS[slug]

    resolution = str(data.get("video_resolution") or settings.default_video_resolution)
    if resolution not in spec.resolutions:
        resolution = spec.default_resolution

    raw_dur = data.get("video_duration", settings.default_video_duration)
    try:
        duration = int(raw_dur)
    except (TypeError, ValueError):
        duration = settings.default_video_duration
    if duration == -1 and not spec.supports_auto_duration:
        duration = spec.min_duration
    elif duration != -1:
        duration = max(spec.min_duration, min(spec.max_duration, duration))

    ratio = str(data.get("video_ratio") or settings.default_video_ratio)
    if ratio not in spec.ratios:
        ratio = "adaptive" if "adaptive" in spec.ratios else spec.ratios[0]

    generate_audio = bool(data.get("generate_audio", settings.default_generate_audio))
    return {
        "model": slug,
        "spec": spec,
        "resolution": resolution,
        "duration": duration,
        "ratio": ratio,
        "generate_audio": generate_audio,
    }


def _effective_image_prefs(data: dict[str, Any], settings: Settings) -> dict[str, Any]:
    slug = str(data.get("image_model") or settings.default_image_model)
    if slug not in IMAGE_MODELS:
        slug = settings.default_image_model
    spec = IMAGE_MODELS[slug]
    size = str(data.get("image_size") or settings.default_image_size)
    aspect_ratio = str(data.get("image_aspect_ratio") or "auto")
    return {
        "model": slug,
        "spec": spec,
        "size": size,
        "aspect_ratio": aspect_ratio,
    }


def _idempotency_key(message: Message, action: str) -> str:
    return f"tg_{message.chat.id}_{message.message_id}_{action}"


def _format_duration_label(duration: int, lang: str) -> str:
    if duration == -1:
        return t("btn_auto_dur", lang)
    return t("duration_seconds", lang, seconds=duration)


def _format_error(exc: Exception, lang: str) -> str:
    if isinstance(exc, InsufficientCreditsError):
        return t("err_insufficient_credits", lang)
    if isinstance(exc, AuthenticationError):
        return t("err_auth", lang)
    if isinstance(exc, RateLimitError):
        retry = (
            t("err_rate_limit_retry", lang, seconds=f"{exc.retry_after:.0f}")
            if exc.retry_after
            else ""
        )
        return t("err_rate_limit", lang, retry=retry)
    if isinstance(exc, TaskFailedError):
        return t("err_task_failed", lang, detail=exc)
    if isinstance(exc, TaskTimeoutError):
        return t("err_task_timeout", lang, detail=exc)
    if isinstance(exc, HotAPIError):
        return t("err_hotapi", lang, detail=exc)
    logger.exception("Unexpected error while handling Telegram request")
    return t("err_unexpected", lang)


def _welcome_text(data: dict[str, Any], settings: Settings, lang: str) -> str:
    video_prefs = _effective_video_prefs(data, settings)
    image_prefs = _effective_image_prefs(data, settings)
    return t(
        "welcome_body",
        lang,
        title=t("welcome_title", lang),
        video_model=video_prefs["spec"].display_name,
        image_model=image_prefs["spec"].display_name,
    )


def _video_options_text(prefs: dict[str, Any], mode: str, lang: str) -> str:
    spec = prefs["spec"]
    mode_key = "mode_i2v" if mode == "i2v" else "mode_t2v"
    ratio_label = (
        t("ratio_auto_label", lang) if prefs["ratio"] == "adaptive" else prefs["ratio"]
    )
    audio_key = "audio_on_label" if prefs["generate_audio"] else "audio_off_label"
    audio_label = t(audio_key, lang)
    return t(
        "video_options_text",
        lang,
        model=spec.display_name,
        mode=t(mode_key, lang),
        summary=t(spec.summary_key, lang),
        resolution=prefs["resolution"],
        duration=_format_duration_label(prefs["duration"], lang),
        ratio=ratio_label,
        audio=audio_label,
    )


def _image_options_text(prefs: dict[str, Any], lang: str) -> str:
    spec = prefs["spec"]
    ar_label = (
        t("ratio_auto_label", lang) if prefs["aspect_ratio"] == "auto" else prefs["aspect_ratio"]
    )
    return t(
        "image_options_text",
        lang,
        model=spec.display_name,
        summary=t(spec.summary_key, lang),
        size=prefs["size"],
        aspect_ratio=ar_label,
    )


async def _safe_edit(message: Message, text: str, reply_markup: Any = None) -> None:
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


async def _run_heartbeat(
    *,
    message: Message,
    status_msg: Message,
    action: str,
    status_key: str,
    model_name: str,
    task_id: str,
    lang: str,
    chat_action_interval: float,
    status_update_interval: float,
) -> None:
    """Periodically send chat upload action and refresh elapsed-time status text."""
    started = time.monotonic()
    last_status_edit = started
    bot = message.bot
    chat_id = message.chat.id

    while True:
        if bot is not None:
            with contextlib.suppress(Exception):
                await bot.send_chat_action(chat_id=chat_id, action=action)

        now = time.monotonic()
        if now - last_status_edit >= status_update_interval:
            elapsed = int(now - started)
            with contextlib.suppress(Exception):
                await status_msg.edit_text(
                    t(status_key, lang, model=model_name, elapsed=elapsed)
                    + t("status_task_line", lang, task_id=task_id)
                )
            last_status_edit = now

        await asyncio.sleep(chat_action_interval)


async def _send_generated_video(
    message: Message,
    client: HotAPIClient,
    task: dict[str, Any],
    caption: str,
    lang: str,
) -> None:
    asset_url = extract_asset_url(task, media_kind="video")
    if not asset_url:
        await message.answer(t("no_video_url", lang), reply_markup=result_actions_kb(lang))
        return
    try:
        video_bytes = await client.download_bytes(asset_url)
        video_file = BufferedInputFile(video_bytes, filename=f"{task['id']}.mp4")
        await message.answer_video(
            video=video_file,
            caption=caption,
            reply_markup=result_actions_kb(lang),
        )
    except Exception:
        logger.warning("Falling back to direct video link for task %s", task.get("id"))
        await message.answer(f"{caption}\n{asset_url}", reply_markup=result_actions_kb(lang))


async def _send_generated_image(
    message: Message,
    client: HotAPIClient,
    task: dict[str, Any],
    caption: str,
    lang: str,
) -> None:
    asset_url = extract_asset_url(task, media_kind="image")
    if not asset_url:
        await message.answer(t("no_image_url", lang), reply_markup=result_actions_kb(lang))
        return
    try:
        image_bytes = await client.download_bytes(asset_url)
        image_file = BufferedInputFile(image_bytes, filename=f"{task['id']}.png")
        await message.answer_photo(
            photo=image_file,
            caption=caption,
            reply_markup=result_actions_kb(lang),
        )
    except Exception:
        logger.warning("Falling back to direct image link for task %s", task.get("id"))
        await message.answer(f"{caption}\n{asset_url}", reply_markup=result_actions_kb(lang))


async def _format_balance_text(
    client: HotAPIClient,
    quota: QuotaStore,
    user_id: int | None,
    lang: str,
) -> str:
    data = await client.get_balance()
    credits = data.get("remaining_credits", "?")
    usd = data.get("remaining_usd", "?")
    status = data.get("status", "unknown")
    lines = [
        t("balance_header", lang, status=status),
        t("balance_remaining", lang, credits=credits, usd=usd),
    ]
    if user_id is not None:
        q_credits, q_daily = await quota.get_balance(user_id)
        if q_credits is not None:
            lines.append(t("balance_quota_credits", lang, credits=q_credits))
        if q_daily is not None:
            lines.append(t("balance_quota_daily", lang, daily=q_daily))
    lines.append(t("balance_topup", lang))
    return "\n".join(lines)


async def _check_quota(
    message: Message,
    quota: QuotaStore,
    user_id: int | None,
    lang: str,
) -> bool:
    if user_id is None:
        return True
    decision = await quota.check_and_reserve(user_id, cost=1)
    if decision.allowed:
        return True
    key = "quota_exceeded_daily" if decision.reason == "daily" else "quota_exceeded_credits"
    await message.answer(t(key, lang))
    return False


async def _execute_t2v(
    message: Message,
    client: HotAPIClient,
    quota: QuotaStore,
    settings: Settings,
    prefs: dict[str, Any],
    prompt: str,
    lang: str,
) -> None:
    user_id = message.from_user.id if message.from_user else None
    if not await _check_quota(message, quota, user_id, lang):
        return

    model_slug = prefs["model"]
    model_name = model_display_name(model_slug)
    status_msg = await message.answer(t("status_submitting_video", lang, model=model_name))
    heartbeat_task: asyncio.Task[None] | None = None

    try:
        created = await client.submit_text_to_video(
            model_slug,
            prompt,
            duration_seconds=prefs["duration"],
            resolution=prefs["resolution"],
            ratio=prefs["ratio"],
            generate_audio=prefs["generate_audio"],
            idempotency_key=_idempotency_key(message, "t2v"),
        )
        task_id = created["id"]
        await status_msg.edit_text(
            t("status_generating_video", lang, model=model_name, elapsed=0)
            + t("status_task_line", lang, task_id=task_id)
        )
        heartbeat_task = asyncio.create_task(
            _run_heartbeat(
                message=message,
                status_msg=status_msg,
                action="upload_video",
                status_key="status_generating_video",
                model_name=model_name,
                task_id=task_id,
                lang=lang,
                chat_action_interval=settings.chat_action_interval_seconds,
                status_update_interval=settings.status_update_interval_seconds,
            )
        )
        finished = await client.wait_for_task(task_id, initial_task=created)
        cost = finished.get("actual_credits_cost") or finished.get("estimated_credits_cost")
        cost_text = t("caption_credits", lang, credits=cost) if cost is not None else ""
        await _send_generated_video(message, client, finished, f"{model_name}{cost_text}", lang)
        await status_msg.delete()
    except Exception as exc:
        if user_id is not None:
            await quota.refund(user_id, cost=1)
        await status_msg.edit_text(_format_error(exc, lang))
    finally:
        if heartbeat_task is not None:
            heartbeat_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat_task


async def _execute_t2i(
    message: Message,
    client: HotAPIClient,
    quota: QuotaStore,
    settings: Settings,
    prefs: dict[str, Any],
    prompt: str,
    lang: str,
) -> None:
    user_id = message.from_user.id if message.from_user else None
    if not await _check_quota(message, quota, user_id, lang):
        return

    model_slug = prefs["model"]
    model_name = model_display_name(model_slug)
    aspect_ratio = None if prefs["aspect_ratio"] == "auto" else prefs["aspect_ratio"]
    status_msg = await message.answer(t("status_submitting_image", lang, model=model_name))
    heartbeat_task: asyncio.Task[None] | None = None

    try:
        created = await client.submit_text_to_image(
            model_slug,
            prompt,
            size=prefs["size"],
            aspect_ratio=aspect_ratio,
            idempotency_key=_idempotency_key(message, "t2i"),
        )
        task_id = created["id"]
        await status_msg.edit_text(
            t("status_generating_image", lang, model=model_name, elapsed=0)
            + t("status_task_line", lang, task_id=task_id)
        )
        heartbeat_task = asyncio.create_task(
            _run_heartbeat(
                message=message,
                status_msg=status_msg,
                action="upload_photo",
                status_key="status_generating_image",
                model_name=model_name,
                task_id=task_id,
                lang=lang,
                chat_action_interval=settings.chat_action_interval_seconds,
                status_update_interval=settings.status_update_interval_seconds,
            )
        )
        finished = await client.wait_for_task(task_id, initial_task=created)
        cost = finished.get("actual_credits_cost") or finished.get("estimated_credits_cost")
        cost_text = t("caption_credits", lang, credits=cost) if cost is not None else ""
        await _send_generated_image(message, client, finished, f"{model_name}{cost_text}", lang)
        await status_msg.delete()
    except Exception as exc:
        if user_id is not None:
            await quota.refund(user_id, cost=1)
        await status_msg.edit_text(_format_error(exc, lang))
    finally:
        if heartbeat_task is not None:
            heartbeat_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat_task


async def _execute_i2v(
    message: Message,
    client: HotAPIClient,
    quota: QuotaStore,
    settings: Settings,
    prefs: dict[str, Any],
    prompt: str,
    lang: str,
) -> None:
    if not message.photo or message.bot is None:
        return
    user_id = message.from_user.id if message.from_user else None
    if not await _check_quota(message, quota, user_id, lang):
        return

    model_slug = prefs["model"]
    model_name = model_display_name(model_slug)
    status_msg = await message.answer(t("status_uploading_photo", lang, model=model_name))
    heartbeat_task: asyncio.Task[None] | None = None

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
            model_slug,
            image_url,
            prompt,
            duration_seconds=prefs["duration"],
            resolution=prefs["resolution"],
            ratio=prefs["ratio"],
            generate_audio=prefs["generate_audio"],
            idempotency_key=_idempotency_key(message, "i2v"),
        )
        task_id = created["id"]
        await status_msg.edit_text(
            t("status_animating_photo", lang, model=model_name, elapsed=0)
            + t("status_task_line", lang, task_id=task_id)
        )
        heartbeat_task = asyncio.create_task(
            _run_heartbeat(
                message=message,
                status_msg=status_msg,
                action="upload_video",
                status_key="status_animating_photo",
                model_name=model_name,
                task_id=task_id,
                lang=lang,
                chat_action_interval=settings.chat_action_interval_seconds,
                status_update_interval=settings.status_update_interval_seconds,
            )
        )
        finished = await client.wait_for_task(task_id, initial_task=created)
        cost = finished.get("actual_credits_cost") or finished.get("estimated_credits_cost")
        cost_text = t("caption_credits", lang, credits=cost) if cost is not None else ""
        caption = f"{model_name}{t('caption_i2v_suffix', lang)}{cost_text}"
        await _send_generated_video(message, client, finished, caption, lang)
        await status_msg.delete()
    except Exception as exc:
        if user_id is not None:
            await quota.refund(user_id, cost=1)
        await status_msg.edit_text(_format_error(exc, lang))
    finally:
        if heartbeat_task is not None:
            heartbeat_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat_task


async def _show_model_picker(
    target: Message,
    state: FSMContext,
    settings: Settings,
    mode: str,
    lang: str,
    *,
    edit: bool,
) -> None:
    data = await state.get_data()
    await state.set_state(GenerationFlow.choosing_model)
    await state.update_data(mode=mode)
    if mode in {"t2v", "i2v"}:
        active = _effective_video_prefs(data, settings)["model"]
        mode_label = t("mode_i2v" if mode == "i2v" else "mode_t2v", lang)
        text = t("choose_video_model", lang, mode=mode_label)
    else:
        active = _effective_image_prefs(data, settings)["model"]
        text = t("choose_image_model", lang)
    markup = model_picker_kb(mode, active, lang)
    if edit:
        await _safe_edit(target, text, reply_markup=markup)
    else:
        await target.answer(text, reply_markup=markup)


async def _show_options_panel(
    target: Message,
    state: FSMContext,
    settings: Settings,
    mode: str,
    lang: str,
) -> None:
    data = await state.get_data()
    await state.set_state(GenerationFlow.configuring_options)
    if mode in {"t2v", "i2v"}:
        prefs = _effective_video_prefs(data, settings)
        text = _video_options_text(prefs, mode, lang)
        markup = video_options_kb(
            prefs["spec"],
            mode=mode,
            resolution=prefs["resolution"],
            duration=prefs["duration"],
            ratio=prefs["ratio"],
            generate_audio=prefs["generate_audio"],
            lang=lang,
        )
    else:
        prefs = _effective_image_prefs(data, settings)
        text = _image_options_text(prefs, lang)
        markup = image_options_kb(
            prefs["spec"],
            size=prefs["size"],
            aspect_ratio=prefs["aspect_ratio"],
            lang=lang,
        )
    await _safe_edit(target, text, reply_markup=markup)


def build_router(
    client: HotAPIClient,
    settings: Settings,
    quota: QuotaStore | None = None,
) -> Router:
    """Create and configure an aiogram Router bound to `client`, `settings`, and `quota`."""
    router = Router(name="hotapi")
    quota_store: QuotaStore = quota if quota is not None else UnlimitedQuotaStore()

    @router.message(Command("start", "help"))
    async def cmd_start(message: Message, state: FSMContext, lang: str | None = None) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        await state.set_state(None)
        data = await state.get_data()
        await message.answer(
            _welcome_text(data, settings, resolved_lang),
            reply_markup=main_menu_kb(resolved_lang),
        )

    @router.message(Command("cancel"))
    async def cmd_cancel(message: Message, state: FSMContext, lang: str | None = None) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        await state.set_state(None)
        await message.answer(
            t("cancelled", resolved_lang),
            reply_markup=main_menu_kb(resolved_lang),
        )

    @router.message(Command("balance"))
    async def cmd_balance(message: Message, lang: str | None = None) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        user_id = message.from_user.id if message.from_user else None
        try:
            text = await _format_balance_text(client, quota_store, user_id, resolved_lang)
        except Exception as exc:
            await message.answer(_format_error(exc, resolved_lang))
            return
        await message.answer(text, reply_markup=result_actions_kb(resolved_lang))

    @router.message(Command("video"))
    async def cmd_video(
        message: Message,
        command: CommandObject,
        state: FSMContext,
        lang: str | None = None,
    ) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        prompt = (command.args or "").strip()
        if not prompt:
            await _show_model_picker(message, state, settings, "t2v", resolved_lang, edit=False)
            return
        data = await state.get_data()
        prefs = _effective_video_prefs(data, settings)
        await _execute_t2v(message, client, quota_store, settings, prefs, prompt, resolved_lang)

    @router.message(Command("image"))
    async def cmd_image(
        message: Message,
        command: CommandObject,
        state: FSMContext,
        lang: str | None = None,
    ) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        prompt = (command.args or "").strip()
        if not prompt:
            await _show_model_picker(message, state, settings, "t2i", resolved_lang, edit=False)
            return
        data = await state.get_data()
        prefs = _effective_image_prefs(data, settings)
        await _execute_t2i(message, client, quota_store, settings, prefs, prompt, resolved_lang)

    @router.callback_query(MenuCB.filter())
    async def on_menu_action(
        callback: CallbackQuery,
        callback_data: MenuCB,
        state: FSMContext,
        lang: str | None = None,
    ) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        if not isinstance(callback.message, Message):
            await callback.answer()
            return

        action = callback_data.action
        if action == "home":
            await state.set_state(None)
            data = await state.get_data()
            await _safe_edit(
                callback.message,
                _welcome_text(data, settings, resolved_lang),
                reply_markup=main_menu_kb(resolved_lang),
            )
            await callback.answer()
            return

        if action == "lang":
            new_lang = "ru" if resolved_lang == "en" else "en"
            await state.update_data(lang=new_lang)
            data = await state.get_data()
            await _safe_edit(
                callback.message,
                _welcome_text(data, settings, new_lang),
                reply_markup=main_menu_kb(new_lang),
            )
            await callback.answer(t("lang_updated", new_lang))
            return

        if action == "cancel":
            await state.set_state(None)
            await _safe_edit(
                callback.message,
                t("cancelled", resolved_lang),
                reply_markup=main_menu_kb(resolved_lang),
            )
            await callback.answer()
            return

        if action == "balance":
            user_id = callback.from_user.id if callback.from_user else None
            try:
                text = await _format_balance_text(client, quota_store, user_id, resolved_lang)
            except Exception as exc:
                text = _format_error(exc, resolved_lang)
            await _safe_edit(callback.message, text, reply_markup=result_actions_kb(resolved_lang))
            await callback.answer()
            return

        if action in {"t2v", "i2v", "t2i"}:
            await _show_model_picker(
                callback.message,
                state,
                settings,
                action,
                resolved_lang,
                edit=True,
            )
            await callback.answer()
            return

        await callback.answer()

    @router.callback_query(ModelCB.filter())
    async def on_model_selected(
        callback: CallbackQuery,
        callback_data: ModelCB,
        state: FSMContext,
        lang: str | None = None,
    ) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        if not isinstance(callback.message, Message):
            await callback.answer()
            return

        mode = callback_data.mode
        if mode in {"t2v", "i2v"}:
            spec = get_video_model_by_short_id(callback_data.model)
            if spec is None:
                await callback.answer()
                return
            await state.update_data(mode=mode, video_model=spec.slug)
        else:
            img_spec = get_image_model_by_short_id(callback_data.model)
            if img_spec is None:
                await callback.answer()
                return
            await state.update_data(mode="t2i", image_model=img_spec.slug)

        await _show_options_panel(callback.message, state, settings, mode, resolved_lang)
        await callback.answer()

    @router.callback_query(OptCB.filter())
    async def on_option_changed(
        callback: CallbackQuery,
        callback_data: OptCB,
        state: FSMContext,
        lang: str | None = None,
    ) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        if not isinstance(callback.message, Message):
            await callback.answer()
            return

        data = await state.get_data()
        mode = str(data.get("mode") or "t2v")
        key = callback_data.key
        value = callback_data.value

        if key == "back":
            await _show_model_picker(
                callback.message,
                state,
                settings,
                value or mode,
                resolved_lang,
                edit=True,
            )
            await callback.answer()
            return

        if key == "next":
            next_mode = value or mode
            if next_mode == "i2v":
                prefs = _effective_video_prefs(data, settings)
                await state.set_state(GenerationFlow.waiting_photo)
                await state.update_data(mode="i2v")
                await _safe_edit(
                    callback.message,
                    t(
                        "photo_request_i2v",
                        resolved_lang,
                        model=prefs["spec"].display_name,
                        resolution=prefs["resolution"],
                        duration=_format_duration_label(prefs["duration"], resolved_lang),
                    ),
                    reply_markup=cancel_kb(resolved_lang),
                )
            elif next_mode == "t2i":
                prefs = _effective_image_prefs(data, settings)
                await state.set_state(GenerationFlow.waiting_prompt)
                await state.update_data(mode="t2i")
                await _safe_edit(
                    callback.message,
                    t(
                        "prompt_request_t2i",
                        resolved_lang,
                        model=prefs["spec"].display_name,
                        size=prefs["size"],
                    ),
                    reply_markup=cancel_kb(resolved_lang),
                )
            else:
                prefs = _effective_video_prefs(data, settings)
                await state.set_state(GenerationFlow.waiting_prompt)
                await state.update_data(mode="t2v")
                await _safe_edit(
                    callback.message,
                    t(
                        "prompt_request_t2v",
                        resolved_lang,
                        model=prefs["spec"].display_name,
                        resolution=prefs["resolution"],
                        duration=_format_duration_label(prefs["duration"], resolved_lang),
                    ),
                    reply_markup=cancel_kb(resolved_lang),
                )
            await callback.answer()
            return

        if key == "res":
            await state.update_data(video_resolution=value)
        elif key == "dur":
            with contextlib.suppress(ValueError):
                await state.update_data(video_duration=int(value))
        elif key == "ratio":
            await state.update_data(video_ratio=value)
        elif key == "audio":
            await state.update_data(generate_audio=value == "1")
        elif key == "size":
            await state.update_data(image_size=value)
        elif key == "ar":
            await state.update_data(image_aspect_ratio=value)

        await _show_options_panel(callback.message, state, settings, mode, resolved_lang)
        await callback.answer()

    @router.message(StateFilter(GenerationFlow.waiting_prompt), F.text & ~F.text.startswith("/"))
    async def handle_prompt_text(
        message: Message,
        state: FSMContext,
        lang: str | None = None,
    ) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        prompt = (message.text or "").strip()
        if not prompt:
            return
        data = await state.get_data()
        mode = str(data.get("mode") or "t2v")
        await state.set_state(None)
        if mode == "t2i":
            prefs = _effective_image_prefs(data, settings)
            await _execute_t2i(message, client, quota_store, settings, prefs, prompt, resolved_lang)
        else:
            prefs = _effective_video_prefs(data, settings)
            await _execute_t2v(message, client, quota_store, settings, prefs, prompt, resolved_lang)

    @router.message(F.photo)
    async def handle_image_to_video(
        message: Message,
        state: FSMContext,
        lang: str | None = None,
    ) -> None:
        resolved_lang = normalize_lang(lang, default=settings.bot_lang)
        prompt = (message.caption or "").strip()
        if prompt.startswith("/i2v"):
            prompt = prompt[4:].strip()
        data = await state.get_data()
        prefs = _effective_video_prefs(data, settings)
        await state.set_state(None)
        await _execute_i2v(message, client, quota_store, settings, prefs, prompt, resolved_lang)

    return router
