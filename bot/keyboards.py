"""Typed CallbackData classes and inline keyboard builders for aiogram 3."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.i18n import t
from bot.models import (
    IMAGE_MODELS,
    VALID_IMAGE_ASPECT_RATIOS,
    VALID_IMAGE_SIZES,
    VIDEO_MODELS,
    ImageModelSpec,
    VideoModelSpec,
)


class MenuCB(CallbackData, prefix="menu"):
    """Top-level navigation actions."""

    action: str  # home | t2v | i2v | t2i | balance | lang | cancel


class ModelCB(CallbackData, prefix="mdl"):
    """Model selection callback using compact short IDs."""

    mode: str  # t2v | i2v | t2i
    model: str  # short_id from bot.models


class OptCB(CallbackData, prefix="opt", sep="|"):
    """Option toggle and wizard actions (uses '|' so ratios like '16:9' pack cleanly)."""

    key: str  # res | dur | ratio | audio | size | ar | back | next
    value: str = ""


def main_menu_kb(lang: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text=t("btn_t2v", lang),
            callback_data=MenuCB(action="t2v").pack(),
        ),
        InlineKeyboardButton(
            text=t("btn_i2v", lang),
            callback_data=MenuCB(action="i2v").pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text=t("btn_t2i", lang),
            callback_data=MenuCB(action="t2i").pack(),
        ),
        InlineKeyboardButton(
            text=t("btn_balance", lang),
            callback_data=MenuCB(action="balance").pack(),
        ),
    )
    builder.row(
        InlineKeyboardButton(
            text=t("btn_lang", lang),
            callback_data=MenuCB(action="lang").pack(),
        ),
    )
    return builder.as_markup()


def model_picker_kb(mode: str, active_slug: str, lang: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if mode in {"t2v", "i2v"}:
        for spec in VIDEO_MODELS.values():
            prefix = "✓ " if spec.slug == active_slug else ""
            builder.row(
                InlineKeyboardButton(
                    text=f"{prefix}{spec.display_name}",
                    callback_data=ModelCB(mode=mode, model=spec.short_id).pack(),
                )
            )
    else:
        for spec in IMAGE_MODELS.values():
            prefix = "✓ " if spec.slug == active_slug else ""
            builder.row(
                InlineKeyboardButton(
                    text=f"{prefix}{spec.display_name}",
                    callback_data=ModelCB(mode="t2i", model=spec.short_id).pack(),
                )
            )

    builder.row(
        InlineKeyboardButton(
            text=t("btn_back", lang),
            callback_data=MenuCB(action="home").pack(),
        ),
        InlineKeyboardButton(
            text=t("btn_cancel", lang),
            callback_data=MenuCB(action="cancel").pack(),
        ),
    )
    return builder.as_markup()


def video_options_kb(
    spec: VideoModelSpec,
    *,
    mode: str,
    resolution: str,
    duration: int,
    ratio: str,
    generate_audio: bool,
    lang: str,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    # Resolution row
    res_buttons = [
        InlineKeyboardButton(
            text=f"✓ {res}" if res == resolution else res,
            callback_data=OptCB(key="res", value=res).pack(),
        )
        for res in spec.resolutions
    ]
    builder.row(*res_buttons)

    # Duration row
    dur_buttons = []
    for preset in spec.duration_presets:
        label = (
            t("btn_auto_dur", lang)
            if preset == -1
            else t("duration_seconds", lang, seconds=preset)
        )
        mark = "✓ " if preset == duration else ""
        dur_buttons.append(
            InlineKeyboardButton(
                text=f"{mark}{label}",
                callback_data=OptCB(key="dur", value=str(preset)).pack(),
            )
        )
    builder.row(*dur_buttons)

    # Aspect ratio row (only T2V or models supporting ratio on I2V)
    if mode == "t2v" or spec.supports_i2v_ratio:
        shown_ratios = [
            r for r in ("16:9", "9:16", "1:1", "4:3", "3:4", "adaptive") if r in spec.ratios
        ]
        ratio_buttons = []
        for r in shown_ratios:
            label = t("ratio_auto_label", lang) if r == "adaptive" else r
            mark = "✓ " if r == ratio else ""
            ratio_buttons.append(
                InlineKeyboardButton(
                    text=f"{mark}{label}",
                    callback_data=OptCB(key="ratio", value=r).pack(),
                )
            )
        builder.row(*ratio_buttons[:3])
        if len(ratio_buttons) > 3:
            builder.row(*ratio_buttons[3:])

    # Audio toggle
    audio_label = t("btn_audio_on", lang) if generate_audio else t("btn_audio_off", lang)
    builder.row(
        InlineKeyboardButton(
            text=audio_label,
            callback_data=OptCB(key="audio", value="0" if generate_audio else "1").pack(),
        )
    )

    # Continue button
    next_label = t("btn_upload_photo", lang) if mode == "i2v" else t("btn_enter_prompt", lang)
    builder.row(
        InlineKeyboardButton(
            text=next_label,
            callback_data=OptCB(key="next", value=mode).pack(),
        )
    )

    builder.row(
        InlineKeyboardButton(
            text=t("btn_back", lang),
            callback_data=OptCB(key="back", value=mode).pack(),
        ),
        InlineKeyboardButton(
            text=t("btn_cancel", lang),
            callback_data=MenuCB(action="cancel").pack(),
        ),
    )
    return builder.as_markup()


def image_options_kb(
    spec: ImageModelSpec,
    *,
    size: str,
    aspect_ratio: str,
    lang: str,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if spec.kind == "seedream":
        size_buttons = [
            InlineKeyboardButton(
                text=f"✓ {s}" if s == size else s,
                callback_data=OptCB(key="size", value=s).pack(),
            )
            for s in VALID_IMAGE_SIZES
        ]
        builder.row(*size_buttons)

        ar_choices = ("1:1", "16:9", "9:16", "4:3", "3:4")
        ar_buttons = [
            InlineKeyboardButton(
                text=f"✓ {ar}" if ar == aspect_ratio else ar,
                callback_data=OptCB(key="ar", value=ar).pack(),
            )
            for ar in ar_choices
            if ar in VALID_IMAGE_ASPECT_RATIOS
        ]
        auto_label = t("ratio_auto_label", lang)
        builder.row(
            InlineKeyboardButton(
                text=f"✓ {auto_label}" if aspect_ratio == "auto" else auto_label,
                callback_data=OptCB(key="ar", value="auto").pack(),
            ),
            *ar_buttons[:2],
        )
        builder.row(*ar_buttons[2:])

    builder.row(
        InlineKeyboardButton(
            text=t("btn_enter_prompt", lang),
            callback_data=OptCB(key="next", value="t2i").pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=t("btn_back", lang),
            callback_data=OptCB(key="back", value="t2i").pack(),
        ),
        InlineKeyboardButton(
            text=t("btn_cancel", lang),
            callback_data=MenuCB(action="cancel").pack(),
        ),
    )
    return builder.as_markup()


def cancel_kb(lang: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text=t("btn_cancel", lang),
            callback_data=MenuCB(action="cancel").pack(),
        )
    )
    return builder.as_markup()


def result_actions_kb(lang: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text=t("btn_new", lang),
            callback_data=MenuCB(action="home").pack(),
        )
    )
    return builder.as_markup()
