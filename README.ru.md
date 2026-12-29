# HotAPI Telegram AI Video & Image Bot — шаблон на `aiogram 3`

Готовый к запуску open-source шаблон Telegram-бота на **Python 3.11+ и `aiogram 3`** для генерации **видео по тексту (T2V)**, **видео по фото (I2V)** и **изображений по тексту (T2I)**: FSM-мастер с inline-клавиатурами, типизированный `CallbackData`, middleware доступа и блокировки параллельных задач, подключаемые Redis/SQLite-квоты, двуязычный интерфейс RU/EN и Docker — на базе асинхронного REST API [HotAPI](https://hotapi.ai/ru?ref=TG_STARTER).

> English version: [README.md](README.md)

## Что внутри

- **Современный UX на `aiogram 3`**: пошаговый FSM-мастер (`bot/states.py`) и типизированный `CallbackData` (`bot/keyboards.py`) — выбор режима, понятные названия моделей (`Seedance 2.6 Flash`, `Seedance 2.6`, `Wan 3.0`, `HappyWan`, `Seedream 5.5`, `Z-Image Pro`), кнопки разрешения / длительности / соотношения сторон / звука и отмена; быстрые команды `/video`, `/image`, `/balance`, `/cancel` и авто-регистрация меню через `set_my_commands`.
- **Middleware продакшн-уровня (`bot/middlewares.py`)**: один `BaseMiddleware` проверяет `ALLOWED_TELEGRAM_USER_IDS`, подставляет язык пользователя и держит per-user `asyncio.Lock`, чтобы один пользователь не запускал несколько параллельных платных задач (меню и `/cancel` при этом остаются отзывчивыми).
- **Живой прогресс**: фоновый heartbeat `send_chat_action` (`upload_video` / `upload_photo`) и обновление времени ожидания в статус-сообщении с гарантированной отменой в `finally`.
- **Гибкое хранилище и режим работы**: `MemoryStorage` + polling по умолчанию; опционально `REDIS_URL` (`RedisStorage` с безопасным откатом к `MemoryStorage`) и webhook через `WEBHOOK_URL` / `WEBHOOK_PORT` (`aiogram.webhook.aiohttp_server`).
- **Лёгкие квоты (`bot/quota.py`)**: интерфейс `QuotaStore` с реализацией `UnlimitedQuotaStore` (по умолчанию) и `SQLiteQuotaStore` без тяжёлой ORM — баланс кредитов, дневной лимит (UTC), атомарное резервирование/возврат и идемпотентный `add_credits` под оплату Telegram Stars (`XTR`) или CryptoBot.
- **Двуязычность RU / EN (`bot/i18n.py`)**: язык по умолчанию через `BOT_LANG=ru|en` и кнопка переключения прямо в `/start`.
- **Надёжный клиент HotAPI (`bot/hotapi_client.py`)**: заголовки `Idempotency-Key`, обработка `429 Retry-After`, отдельный HTTP-клиент для скачивания файлов (API-ключ не утекает на CDN) и лимит размера 50 МБ.

## Почему HotAPI удобен для Telegram-ботов

- **Оплата USDT (`TRC-20` / `TON` / `BSC`)** — 0% комиссия платформы, без зарубежной карты
- **Без KYC** — аккаунт и ключ `hk_live_...` выпускаются за минуту
- **Пополнение от $10** (`1 000 кредитов = $1`), кредиты **не сгорают**, без подписок
- **100% автоматический возврат за неудачные задачи** — платите только за успешные генерации

## Архитектура

```text
bot/
  config.py          # Настройки из env (язык, Redis, квоты, webhook)
  i18n.py            # Полный словарь строк EN и RU
  models.py          # Проверенные эндпоинты HotAPI и сборщики payload
  hotapi_client.py   # Асинхронный httpx-клиент с опросом задач и Retry-After
  states.py          # FSM StatesGroup (выбор модели -> настройки -> промпт/фото)
  keyboards.py       # Типизированный CallbackData и InlineKeyboardMarkup
  middlewares.py     # Allowlist, i18n и per-user asyncio.Lock
  quota.py           # QuotaStore, UnlimitedQuotaStore и SQLiteQuotaStore
  handlers.py        # Мастер, быстрые команды, heartbeat и обработка ошибок
  main.py            # Инициализация storage/quota, set_my_commands, polling/webhook
tests/               # Тесты моделей, клиента, i18n, квот, middleware и хендлеров
```

## Быстрый старт

### 1. Получите токены

1. Создайте бота в [@BotFather](https://t.me/BotFather) и скопируйте `TELEGRAM_BOT_TOKEN`.
2. Выпустите API-ключ в кабинете [HotAPI](https://hotapi.ai/ru?ref=TG_STARTER) (`Dashboard → API keys`, формат `hk_live_...`).

### 2. Настройте `.env`

```bash
cp .env.example .env
# Укажите TELEGRAM_BOT_TOKEN и HOTAPI_API_KEY
# При желании: BOT_LANG=ru, ALLOWED_TELEGRAM_USER_IDS=123456, REDIS_URL=..., QUOTA_DB_PATH=data/quotas.sqlite3
```

### 3a. Локальный запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Для хранения FSM в Redis:
# pip install ".[redis]"
python -m bot.main
```

### 3b. Запуск через Docker Compose

```bash
docker compose up --build -d
docker compose logs -f
```

## Команды и сценарии

| Действие | Результат |
| --- | --- |
| `/start`, `/help` | Интерактивное меню (выбор режима, баланс, переключение RU ↔ EN) |
| `/video` | Мастер выбора модели и параметров для видео по тексту |
| `/video <промпт>` | Быстрый запуск Text-to-Video с сохранёнными настройками |
| `/image` | Мастер выбора модели и параметров для изображений |
| `/image <промпт>` | Быстрый запуск Text-to-Image с сохранёнными настройками |
| *Фото (+ подпись)* | Загрузка через `POST /v1/uploads` и анимация Image-to-Video |
| `/balance` | Баланс HotAPI и локальная квота пользователя (если включена) |
| `/cancel` | Отмена текущего шага с сохранением выбранных настроек |

## Хук оплаты (Telegram Stars `XTR` / CryptoBot)

Включите `QUOTA_DB_PATH=data/quotas.sqlite3` (и при необходимости `QUOTA_INITIAL_CREDITS` / `QUOTA_DAILY_LIMIT`). После проверки платежа на стороне сервера начислите кредиты идемпотентно по ID транзакции:

```python
await quota_store.add_credits(
    user_id=message.from_user.id,
    amount=credits_to_grant,
    reference=f"stars:{message.successful_payment.telegram_payment_charge_id}",
)
```

При ошибке или таймауте генерации бот автоматически вызывает `quota_store.refund(user_id, cost=1)`.

## Используемые эндпоинты HotAPI

- Авторизация: `Authorization: Bearer <HOTAPI_API_KEY>` · Базовый URL: `https://api.hotapi.ai`
- Видео (T2V и I2V):
  - **Seedance 2.6 Flash**: `POST /v1/seedance-2.6-flash-spicy/text-to-video` и `/image-to-video` (`480p`/`720p`/`1080p`, `4–30s` или авто `-1`)
  - **Seedance 2.6**: `POST /v1/seedance-2.6-spicy/text-to-video` и `/image-to-video` (`720p`/`1080p`/`4k`, `4–30s` или авто `-1`)
  - **Wan 3.0**: `POST /v1/w3.0-spicy/text-to-video` и `/image-to-video` (`480p`/`720p`/`1080p`, `2–30s`)
  - **HappyWan**: `POST /v1/happywan-spicy/text-to-video` и `/image-to-video` (`480p`/`720p`/`1080p`, `2–45s` или авто `-1`)
- Изображения (T2I):
  - **Seedream 5.5**: `POST /v1/seedream-5.5-spicy/text-to-image` (`1K`/`1.5K`/`2K`/`4K`, `aspect_ratio`)
  - **Z-Image Pro**: `POST /v1/z-image-spicy-pro` (`width` / `height` `256–2560`)
- Загрузка фото: `POST /v1/uploads` (`multipart/form-data`, поле `file`)
- Опрос статуса: `GET /v1/tasks/{id}` (активные: `pending`, `queued`, `processing`; финальные: `succeeded`, `failed`, `cancelled`, `expired`)
- Баланс: `GET /v1/balance`

OpenAPI-спецификация: [api.hotapi.ai/docs/json](https://api.hotapi.ai/docs/json) · Документация: [hotapi.ai/ru/docs/getting-started](https://hotapi.ai/ru/docs/getting-started?ref=TG_STARTER)

## Разработка и тесты

```bash
pip install -e ".[dev]"
pytest -v
ruff check .
python -m compileall -q bot tests
```

## Полезные советы

- Для личного бота задайте `ALLOWED_TELEGRAM_USER_IDS`, чтобы посторонние не тратили баланс.
- Укажите `REDIS_URL` (`pip install ".[redis]"`), чтобы сохранять язык и выбранные модели между перезапусками.
- Для режима webhook задайте `WEBHOOK_URL`, `WEBHOOK_PORT` и `WEBHOOK_SECRET`.
- Для роликов без звука (и более стабильной генерации на поддерживаемых моделях) установите `DEFAULT_GENERATE_AUDIO=false` или выключите звук кнопкой в меню.

## Лицензия

MIT — см. [LICENSE](LICENSE).
