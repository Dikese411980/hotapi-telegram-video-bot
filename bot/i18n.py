"""Lightweight English & Russian localization dictionary for the bot UI."""

from __future__ import annotations

SUPPORTED_LANGS: tuple[str, ...] = ("en", "ru")
DEFAULT_LANG = "en"

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        # Bot menu commands
        "cmd_start": "Open interactive menu",
        "cmd_video": "Generate video from text",
        "cmd_image": "Generate image from text",
        "cmd_balance": "Check balance and quota",
        "cmd_cancel": "Cancel current step",
        # Main menu & navigation
        "welcome_title": "HotAPI Studio Bot",
        "welcome_body": (
            "{title}\n\n"
            "Generate videos and images with async task polling, inline controls, "
            "and automatic failed-task refunds.\n\n"
            "Active defaults:\n"
            "• Video: {video_model}\n"
            "• Image: {image_model}\n\n"
            "Quick shortcuts: /video <prompt>, /image <prompt>, or send a photo to animate it.\n"
            "Powered by HotAPI — https://hotapi.ai/en?ref=TG_STARTER"
        ),
        "btn_t2v": "🎬 Text-to-Video",
        "btn_i2v": "🖼 Image-to-Video",
        "btn_t2i": "✨ Text-to-Image",
        "btn_balance": "💳 Balance",
        "btn_lang": "🌐 Language: EN → RU",
        "btn_back": "⬅️ Back",
        "btn_cancel": "✖️ Cancel",
        "btn_enter_prompt": "✍️ Enter prompt",
        "btn_upload_photo": "📤 Send photo",
        "btn_new": "➕ New generation",
        "btn_menu": "🏠 Menu",
        "btn_audio_on": "🔊 Audio: ON",
        "btn_audio_off": "🔇 Audio: OFF",
        "btn_auto_dur": "Auto",
        # Mode titles
        "choose_video_model": "Select a video model ({mode}):",
        "choose_image_model": "Select an image model (Text-to-Image):",
        "mode_t2v": "Text-to-Video",
        "mode_i2v": "Image-to-Video",
        "mode_t2i": "Text-to-Image",
        # Model summaries
        "model_summary_seedance_26_flash": "Fast video (480p–1080p, 4–30s, synced audio)",
        "model_summary_seedance_26": "Flagship video (720p–4k, 4–30s, synced audio)",
        "model_summary_w30": "Wan 3.0 video (480p–1080p, 2–30s, optional audio)",
        "model_summary_happywan": "HappyWan video (480p–1080p, 2–45s, native audio)",
        "model_summary_seedream_55": "High-detail image (1K–4K, PNG, aspect presets)",
        "model_summary_z_image_pro": "Fast creative image (custom 256–2560px)",
        # Options panel
        "video_options_text": (
            "Configure {model} ({mode})\n"
            "{summary}\n\n"
            "• Resolution: {resolution}\n"
            "• Duration: {duration}\n"
            "• Ratio: {ratio}\n"
            "• Audio: {audio}\n\n"
            "Tap a setting to adjust, then continue."
        ),
        "image_options_text": (
            "Configure {model} (Text-to-Image)\n"
            "{summary}\n\n"
            "• Size: {size}\n"
            "• Aspect ratio: {aspect_ratio}\n\n"
            "Tap a setting to adjust, then continue."
        ),
        "prompt_request_t2v": "Send your text prompt for {model} ({resolution}, {duration}).",
        "prompt_request_t2i": "Send your text prompt for {model} ({size}).",
        "photo_request_i2v": (
            "Send a photo to animate with {model} ({resolution}, {duration}).\n"
            "Add an optional motion prompt in the photo caption."
        ),
        "ratio_auto_label": "Auto",
        "audio_on_label": "On",
        "audio_off_label": "Off",
        "duration_seconds": "{seconds}s",
        "cancelled": "Current step cancelled. Ready when you are.",
        "lang_updated": "Language switched to English.",
        "usage_video": "Usage: /video <prompt> — or run /video with no arguments for the wizard.",
        "usage_image": "Usage: /image <prompt> — or run /image with no arguments for the wizard.",
        # Middleware & quota
        "access_denied": "Access is restricted to allowed users.",
        "busy": "You already have a generation in progress. Please wait for it to finish.",
        "quota_exceeded_credits": (
            "You have no remaining bot credits.\n"
            "Top up your balance or contact the bot administrator."
        ),
        "quota_exceeded_daily": (
            "Daily generation limit reached. Please try again tomorrow (UTC)."
        ),
        # Status & polling
        "status_submitting_video": "Submitting video task ({model})...",
        "status_submitting_image": "Submitting image task ({model})...",
        "status_uploading_photo": "Uploading photo and queuing {model}...",
        "status_generating_video": "Generating video with {model} ({elapsed}s)...",
        "status_generating_image": "Generating image with {model} ({elapsed}s)...",
        "status_animating_photo": "Animating photo with {model} ({elapsed}s)...",
        "status_task_line": "\nTask ID: {task_id}",
        "caption_credits": " | {credits} credits",
        "caption_i2v_suffix": " (I2V)",
        "no_video_url": "Task succeeded, but no video URL was returned.",
        "no_image_url": "Task succeeded, but no image URL was returned.",
        # Balance
        "balance_header": "HotAPI Balance ({status})",
        "balance_remaining": "Remaining: {credits} credits (${usd})",
        "balance_quota_credits": "Your bot credits: {credits}",
        "balance_quota_daily": "Daily generations left: {daily}",
        "balance_topup": "Top up (USDT / card, from $10): https://hotapi.ai/dashboard/billing?ref=TG_STARTER",
        # Errors
        "err_insufficient_credits": (
            "Insufficient HotAPI credits. Top up at "
            "https://hotapi.ai/dashboard/billing?ref=TG_STARTER"
        ),
        "err_auth": "HotAPI authentication failed. Check HOTAPI_API_KEY.",
        "err_rate_limit": "Rate limit reached on HotAPI{retry}. Please try again shortly.",
        "err_rate_limit_retry": " (retry after {seconds}s)",
        "err_task_failed": "Generation failed (credits refunded automatically): {detail}",
        "err_task_timeout": "Timed out waiting for task completion: {detail}",
        "err_hotapi": "HotAPI error: {detail}",
        "err_unexpected": "Unexpected error while processing your request. Please try again.",
    },
    "ru": {
        # Bot menu commands
        "cmd_start": "Открыть меню",
        "cmd_video": "Видео по тексту",
        "cmd_image": "Изображение по тексту",
        "cmd_balance": "Баланс и квота",
        "cmd_cancel": "Отменить текущий шаг",
        # Main menu & navigation
        "welcome_title": "HotAPI Studio Bot",
        "welcome_body": (
            "{title}\n\n"
            "Генерация видео и изображений с асинхронным опросом задач, кнопками настроек "
            "и автовозвратом кредитов за неудачные запуски.\n\n"
            "Модели по умолчанию:\n"
            "• Видео: {video_model}\n"
            "• Изображения: {image_model}\n\n"
            "Быстрые команды: /video <промпт>, /image <промпт> или отправьте фото для анимации.\n"
            "Работает на HotAPI — https://hotapi.ai/ru?ref=TG_STARTER"
        ),
        "btn_t2v": "🎬 Видео по тексту",
        "btn_i2v": "🖼 Видео по фото",
        "btn_t2i": "✨ Изображение",
        "btn_balance": "💳 Баланс",
        "btn_lang": "🌐 Язык: RU → EN",
        "btn_back": "⬅️ Назад",
        "btn_cancel": "✖️ Отмена",
        "btn_enter_prompt": "✍️ Ввести промпт",
        "btn_upload_photo": "📤 Отправить фото",
        "btn_new": "➕ Новая генерация",
        "btn_menu": "🏠 Меню",
        "btn_audio_on": "🔊 Звук: ВКЛ",
        "btn_audio_off": "🔇 Звук: ВЫКЛ",
        "btn_auto_dur": "Авто",
        # Mode titles
        "choose_video_model": "Выберите модель видео ({mode}):",
        "choose_image_model": "Выберите модель изображений (T2I):",
        "mode_t2v": "Текст → Видео",
        "mode_i2v": "Фото → Видео",
        "mode_t2i": "Текст → Изображение",
        # Model summaries
        "model_summary_seedance_26_flash": "Быстрое видео (480p–1080p, 4–30 с, звук)",
        "model_summary_seedance_26": "Флагманское видео (720p–4k, 4–30 с, звук)",
        "model_summary_w30": "Wan 3.0 видео (480p–1080p, 2–30 с, звук опционально)",
        "model_summary_happywan": "HappyWan видео (480p–1080p, 2–45 с, нативный звук)",
        "model_summary_seedream_55": "Детализированные изображения (1K–4K, PNG)",
        "model_summary_z_image_pro": "Быстрая генерация (свой размер 256–2560px)",
        # Options panel
        "video_options_text": (
            "Настройки {model} ({mode})\n"
            "{summary}\n\n"
            "• Разрешение: {resolution}\n"
            "• Длительность: {duration}\n"
            "• Соотношение сторон: {ratio}\n"
            "• Звук: {audio}\n\n"
            "Нажмите на параметр для изменения и продолжите."
        ),
        "image_options_text": (
            "Настройки {model} (Текст → Изображение)\n"
            "{summary}\n\n"
            "• Размер: {size}\n"
            "• Соотношение сторон: {aspect_ratio}\n\n"
            "Нажмите на параметр для изменения и продолжите."
        ),
        "prompt_request_t2v": "Отправьте промпт для {model} ({resolution}, {duration}).",
        "prompt_request_t2i": "Отправьте промпт для {model} ({size}).",
        "photo_request_i2v": (
            "Отправьте фото для анимации в {model} ({resolution}, {duration}).\n"
            "Описание движения можно добавить в подписи к фото."
        ),
        "ratio_auto_label": "Авто",
        "audio_on_label": "Вкл",
        "audio_off_label": "Выкл",
        "duration_seconds": "{seconds} с",
        "cancelled": "Текущий шаг отменён. Можете начать заново.",
        "lang_updated": "Язык переключён на русский.",
        "usage_video": "Использование: /video <промпт> — или просто /video для выбора настроек.",
        "usage_image": "Использование: /image <промпт> — или просто /image для выбора настроек.",
        # Middleware & quota
        "access_denied": "Доступ ограничен списком разрешённых пользователей.",
        "busy": "У вас уже выполняется генерация. Пожалуйста, дождитесь её завершения.",
        "quota_exceeded_credits": (
            "Кредиты внутри бота закончились.\n"
            "Пополните баланс или обратитесь к администратору."
        ),
        "quota_exceeded_daily": (
            "Достигнут дневной лимит генераций. Попробуйте снова завтра (UTC)."
        ),
        # Status & polling
        "status_submitting_video": "Отправка задачи видео ({model})...",
        "status_submitting_image": "Отправка задачи изображения ({model})...",
        "status_uploading_photo": "Загрузка фото и постановка задачи ({model})...",
        "status_generating_video": "Генерация видео в {model} ({elapsed} с)...",
        "status_generating_image": "Генерация изображения в {model} ({elapsed} с)...",
        "status_animating_photo": "Анимация фото в {model} ({elapsed} с)...",
        "status_task_line": "\nID задачи: {task_id}",
        "caption_credits": " | {credits} кред.",
        "caption_i2v_suffix": " (I2V)",
        "no_video_url": "Задача завершена, но ссылка на видео не вернулась.",
        "no_image_url": "Задача завершена, но ссылка на изображение не вернулась.",
        # Balance
        "balance_header": "Баланс HotAPI ({status})",
        "balance_remaining": "Остаток: {credits} кредитов (${usd})",
        "balance_quota_credits": "Ваши кредиты в боте: {credits}",
        "balance_quota_daily": "Осталось генераций сегодня: {daily}",
        "balance_topup": (
            "Пополнить (USDT TRC-20/TON / карта, от $10): "
            "https://hotapi.ai/dashboard/billing?ref=TG_STARTER"
        ),
        # Errors
        "err_insufficient_credits": (
            "Недостаточно кредитов HotAPI. Пополните баланс: "
            "https://hotapi.ai/dashboard/billing?ref=TG_STARTER"
        ),
        "err_auth": "Ошибка авторизации HotAPI. Проверьте HOTAPI_API_KEY.",
        "err_rate_limit": "Достигнут лимит запросов HotAPI{retry}. Попробуйте чуть позже.",
        "err_rate_limit_retry": " (повтор через {seconds} с)",
        "err_task_failed": "Ошибка генерации (кредиты возвращены автоматически): {detail}",
        "err_task_timeout": "Истекло время ожидания задачи: {detail}",
        "err_hotapi": "Ошибка HotAPI: {detail}",
        "err_unexpected": "Непредвиденная ошибка при обработке запроса. Попробуйте ещё раз.",
    },
}


def normalize_lang(raw: str | None, *, default: str = DEFAULT_LANG) -> str:
    """Return a supported language code (`en` or `ru`)."""
    if not raw:
        return default if default in SUPPORTED_LANGS else DEFAULT_LANG
    code = raw.strip().lower().split("-")[0].split("_")[0]
    if code in SUPPORTED_LANGS:
        return code
    return default if default in SUPPORTED_LANGS else DEFAULT_LANG


def t(key: str, lang: str = DEFAULT_LANG, **kwargs: object) -> str:
    """Translate `key` into `lang`, falling back to English and formatting placeholders."""
    normalized = normalize_lang(lang)
    template = STRINGS[normalized].get(key) or STRINGS[DEFAULT_LANG].get(key)
    if template is None:
        raise KeyError(f"Missing i18n key: {key!r}")
    if kwargs:
        return template.format(**kwargs)
    return template
