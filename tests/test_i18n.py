"""Unit tests for EN/RU localization dictionary parity and formatting."""

from __future__ import annotations

import string

from bot.i18n import STRINGS, normalize_lang, t
from bot.models import IMAGE_MODELS, VIDEO_MODELS


def _placeholders(template: str) -> set[str]:
    return {
        field_name
        for _, field_name, _, _ in string.Formatter().parse(template)
        if field_name is not None
    }


def test_en_and_ru_keys_and_placeholders_match() -> None:
    en = STRINGS["en"]
    ru = STRINGS["ru"]
    assert set(en.keys()) == set(ru.keys())
    for key in en:
        assert ru[key].strip(), f"Empty RU translation for {key!r}"
        assert _placeholders(en[key]) == _placeholders(ru[key]), (
            f"Placeholder mismatch for {key!r}"
        )


def test_model_summary_keys_exist_in_both_languages() -> None:
    for spec in VIDEO_MODELS.values():
        assert t(spec.summary_key, "en")
        assert t(spec.summary_key, "ru")
    for spec in IMAGE_MODELS.values():
        assert t(spec.summary_key, "en")
        assert t(spec.summary_key, "ru")


def test_normalize_lang_and_fallback() -> None:
    assert normalize_lang("ru-RU") == "ru"
    assert normalize_lang("EN_US") == "en"
    assert normalize_lang("de", default="ru") == "ru"
    assert t("btn_balance", "ru") == "💳 Баланс"
    assert "42" in t("duration_seconds", "ru", seconds=42)
