# HotAPI Telegram AI Video & Image Bot Starter

Production-ready, open-source **Python 3.11+ / `aiogram 3`** starter template for building **text-to-video**, **image-to-video**, and **text-to-image** Telegram bots with FSM wizards, typed inline keyboards, access/concurrency middleware, pluggable storage, SQLite quota hooks, bilingual EN/RU UI, and Docker support — powered by the [HotAPI](https://hotapi.ai/en?ref=TG_STARTER) async REST gateway.

> Русская версия: [README.ru.md](README.ru.md)

## Features

- **Modern `aiogram 3` UX**: `StatesGroup` wizard (`bot/states.py`) + typed `CallbackData` inline keyboards (`bot/keyboards.py`) for mode selection, human-friendly model picker (`Seedance 2.6 Flash`, `Seedance 2.6`, `Wan 3.0`, `HappyWan`, `Seedream 5.5`, `Z-Image Pro`), resolution/duration/ratio/audio toggles, and Cancel — plus quick `/video`, `/image`, `/balance`, and `/cancel` shortcuts and auto-registered `set_my_commands`.
- **Production middleware (`bot/middlewares.py`)**: single `BaseMiddleware` enforcing `ALLOWED_TELEGRAM_USER_IDS`, resolving per-user language, and applying a per-user `asyncio.Lock` guard so one user cannot trigger overlapping paid jobs (while keeping `/cancel` and menu navigation responsive).
- **Live progress UX**: background `send_chat_action` (`upload_video` / `upload_photo`) heartbeat and periodic elapsed-time status edits during long video renders, cancelled cleanly in `finally`.
- **Pluggable FSM storage & transport**: defaults to `MemoryStorage` + long polling; supports optional `REDIS_URL` (`RedisStorage` with graceful fallback) and `WEBHOOK_URL` / `WEBHOOK_PORT` via `aiogram.webhook.aiohttp_server`.
- **Lightweight quota hook (`bot/quota.py`)**: `QuotaStore` Protocol with `UnlimitedQuotaStore` (default) and zero-ORM `SQLiteQuotaStore` (per-user credits, UTC daily limits, atomic reservations/refunds, idempotent `add_credits` hook ready for Telegram Stars `XTR` or CryptoBot top-ups).
- **Bilingual EN / RU UI (`bot/i18n.py`)**: `BOT_LANG=en|ru` default plus an in-menu EN ↔ RU toggle button.
- **Safe async REST client (`bot/hotapi_client.py`)**: deterministic `Idempotency-Key` headers, HTTP `429` `Retry-After` backoff, separate download client (never forwards your API key to CDN hosts), and 50 MB Telegram file guard.
- **HotAPI developer billing**: pay-as-you-go from **$10** (`1,000 credits = $1`), **USDT (`TRC-20` / `TON` / `BSC`)** & card on-ramp, **no KYC**, credits never expire, and **100% automatic refund on failed tasks**.

## Architecture

```text
bot/
  config.py          # Typed env configuration (language, Redis, quota, webhook)
  i18n.py            # Complete English & Russian UI string dictionary
  models.py          # Verified HotAPI OpenAPI paths, specs & payload builders
  hotapi_client.py   # Async httpx client with polling, Retry-After & safe downloads
  states.py          # FSM StatesGroup (choosing_model -> configuring_options -> prompt/photo)
  keyboards.py       # Typed CallbackData classes & InlineKeyboardMarkup builders
  middlewares.py     # Allowlist, i18n injection & per-user asyncio.Lock concurrency guard
  quota.py           # QuotaStore Protocol, UnlimitedQuotaStore & SQLiteQuotaStore
  handlers.py        # Wizard callbacks, shortcuts, heartbeat updater & error mapping
  main.py            # Storage/quota wiring, set_my_commands, polling or webhook server
tests/               # Unit tests for models, client, i18n, quota, middleware & handlers
```

## Quick Start

### 1. Get your tokens

1. Create a bot via [@BotFather](https://t.me/BotFather) and copy `TELEGRAM_BOT_TOKEN`.
2. Create a HotAPI API key at [hotapi.ai/dashboard/api-keys](https://hotapi.ai/dashboard/api-keys?ref=TG_STARTER) (`hk_live_...`).

### 2. Configure `.env`

```bash
cp .env.example .env
# Set TELEGRAM_BOT_TOKEN and HOTAPI_API_KEY
# Optional: BOT_LANG=ru, ALLOWED_TELEGRAM_USER_IDS=123456, REDIS_URL=..., QUOTA_DB_PATH=data/quotas.sqlite3
```

### 3a. Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Optional Redis FSM storage:
# pip install ".[redis]"
python -m bot.main
```

### 3b. Run with Docker Compose

```bash
docker compose up --build -d
docker compose logs -f
```

## Commands & Interactive Flow

| Input | Behavior |
| --- | --- |
| `/start`, `/help` | Open interactive menu (mode picker, balance, EN ↔ RU toggle) |
| `/video` | Open Text-to-Video model & options wizard |
| `/video <prompt>` | Quick power-user Text-to-Video run using saved/default settings |
| `/image` | Open Text-to-Image model & options wizard |
| `/image <prompt>` | Quick power-user Text-to-Image run using saved/default settings |
| *Send a photo (+ optional caption)* | Upload via `POST /v1/uploads` and run Image-to-Video |
| `/balance` | Show HotAPI credit balance (plus local bot quota when enabled) |
| `/cancel` | Cancel current FSM step while keeping user preferences |

## Extending with Telegram Stars (`XTR`) or CryptoBot

Enable `QUOTA_DB_PATH=data/quotas.sqlite3` (with `QUOTA_INITIAL_CREDITS` / `QUOTA_DAILY_LIMIT`). When a user completes a payment, verify the amount server-side and credit them idempotently using the provider charge/invoice ID:

```python
await quota_store.add_credits(
    user_id=message.from_user.id,
    amount=credits_to_grant,
    reference=f"stars:{message.successful_payment.telegram_payment_charge_id}",
)
```

Failed or timed-out generation tasks automatically call `quota_store.refund(user_id, cost=1)`.

## Verified HotAPI Endpoints Used

- Auth header: `Authorization: Bearer <HOTAPI_API_KEY>` · Base URL: `https://api.hotapi.ai`
- Video (T2V & I2V):
  - **Seedance 2.6 Flash**: `POST /v1/seedance-2.6-flash-spicy/text-to-video` & `/image-to-video` (`480p`/`720p`/`1080p`, `4–30s` or auto `-1`)
  - **Seedance 2.6**: `POST /v1/seedance-2.6-spicy/text-to-video` & `/image-to-video` (`720p`/`1080p`/`4k`, `4–30s` or auto `-1`)
  - **Wan 3.0**: `POST /v1/w3.0-spicy/text-to-video` & `/image-to-video` (`480p`/`720p`/`1080p`, `2–30s`)
  - **HappyWan**: `POST /v1/happywan-spicy/text-to-video` & `/image-to-video` (`480p`/`720p`/`1080p`, `2–45s` or auto `-1`)
- Image (T2I):
  - **Seedream 5.5**: `POST /v1/seedream-5.5-spicy/text-to-image` (`1K`/`1.5K`/`2K`/`4K`, optional `aspect_ratio`)
  - **Z-Image Pro**: `POST /v1/z-image-spicy-pro` (`width` / `height` `256–2560`)
- Media upload: `POST /v1/uploads` (`multipart/form-data`, field `file`)
- Task polling: `GET /v1/tasks/{id}` (active: `pending`, `queued`, `processing`; terminal: `succeeded`, `failed`, `cancelled`, `expired`)
- Balance check: `GET /v1/balance`

Full OpenAPI spec: [api.hotapi.ai/docs/json](https://api.hotapi.ai/docs/json) · Docs: [hotapi.ai/en/docs/getting-started](https://hotapi.ai/en/docs/getting-started?ref=TG_STARTER)

## Development & Tests

```bash
pip install -e ".[dev]"
pytest -v
ruff check .
python -m compileall -q bot tests
```

## Operational Notes

- Set `ALLOWED_TELEGRAM_USER_IDS` for private bots so unauthorized users cannot spend your API credits.
- Set `REDIS_URL` (`pip install ".[redis]"`) to persist FSM state and per-user language/model settings across restarts.
- Set `WEBHOOK_URL`, `WEBHOOK_PORT`, and `WEBHOOK_SECRET` to run behind a reverse proxy instead of long polling.
- For silent clips (and lower audio-track rejection rates on supported video models), set `DEFAULT_GENERATE_AUDIO=false` or toggle Audio off inside the inline menu.

## License

MIT — see [LICENSE](LICENSE).
