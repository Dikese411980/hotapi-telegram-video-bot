# HotAPI Telegram AI Video & Image Bot Starter

Minimal, production-ready **Python 3.11+ / `aiogram 3`** Telegram bot template for **text-to-video**, **image-to-video**, and **text-to-image** generation powered by [HotAPI](https://hotapi.ai/en?ref=TG_STARTER).

> Русская версия: [README.ru.md](README.ru.md)

## Features

- **Async task submission & polling** against HotAPI's REST v1 gateway (`POST /v1/<model>/<mode>` + `GET /v1/tasks/{id}`)
- **Text-to-video** (`/video <prompt>`), **image-to-video** (send a photo with an optional caption or `/i2v <prompt>`), and **text-to-image** (`/image <prompt>`)
- **Verified live flagship models** out of the box:
  - Video (T2V & I2V): `seedance-2.6-flash-spicy`, `seedance-2.6-spicy`, `w3.0-spicy`, `happywan-unrestricted-spicy`
  - Image (T2I): `seedream-5.5-spicy`, `z-image-spicy-pro`
- **Safe retries & credit protection**: deterministic `Idempotency-Key` headers, automatic `Retry-After` handling on HTTP `429`, optional `ALLOWED_TELEGRAM_USER_IDS` allowlist, and automatic 50 MB download guard
- **Zero-KYC pay-as-you-go**: start from `$10` (`1,000 credits = $1`), credits never expire, USDT (`TRC-20` / `TON` / `BSC`) & card on-ramp, **100% automatic refund on failed tasks**
- **Docker-ready**: non-root `python:3.12-slim` image with read-only filesystem support

## Quick Start

### 1. Get your tokens

1. Create a Telegram bot via [@BotFather](https://t.me/BotFather) and copy `TELEGRAM_BOT_TOKEN`.
2. Create a HotAPI API key at [hotapi.ai/dashboard/api-keys](https://hotapi.ai/dashboard/api-keys?ref=TG_STARTER) (`hk_live_...`).

### 2. Configure environment

```bash
git clone https://github.com/Dikese411980/hotapi-telegram-video-bot.git
cd hotapi-telegram-video-bot
cp .env.example .env
# Edit .env with TELEGRAM_BOT_TOKEN and HOTAPI_API_KEY
```

### 3a. Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

### 3b. Run with Docker Compose

```bash
docker compose up --build -d
docker compose logs -f
```

## Bot Commands

| Command | Description |
| --- | --- |
| `/start`, `/help` | Show usage guide and active default models |
| `/video <prompt>` | Generate a video from text and send the MP4 back |
| `/image <prompt>` | Generate an image from text and send the PNG back |
| *Send a photo + caption* | Upload via `POST /v1/uploads` and animate with image-to-video |
| `/models` | List supported video and image model slugs |
| `/model <slug>` | Switch the current user's active video or image model |
| `/balance` | Check remaining HotAPI credit balance (`GET /v1/balance`) |

## Verified HotAPI Endpoints Used

- Auth header on API calls: `Authorization: Bearer <HOTAPI_API_KEY>`
- Base URL: `https://api.hotapi.ai`
- Video submission:
  - `POST /v1/seedance-2.6-flash-spicy/text-to-video` & `/image-to-video` (`480p`, `720p`, `1080p`; `4–30s`)
  - `POST /v1/seedance-2.6-spicy/text-to-video` & `/image-to-video` (`720p`, `1080p`, `4k`; `4–30s`)
  - `POST /v1/w3.0-spicy/text-to-video` & `/image-to-video` (`480p`, `720p`, `1080p`; `2–30s`)
  - `POST /v1/happywan-unrestricted-spicy/text-to-video` & `/image-to-video` (`480p`, `720p`, `1080p`; `2–15s`)
- Image submission:
  - `POST /v1/seedream-5.5-spicy/text-to-image` (`1K`, `1.5K`, `2K`, `4K`)
  - `POST /v1/z-image-spicy-pro` (`width` / `height` `256–2560`)
- Media upload: `POST /v1/uploads` (`multipart/form-data`, field `file`)
- Task polling: `GET /v1/tasks/{id}` (active: `pending`, `queued`, `processing`; terminal: `succeeded`, `failed`, `cancelled`, `expired`)
- Balance check: `GET /v1/balance`

Full OpenAPI spec: [api.hotapi.ai/docs/json](https://api.hotapi.ai/docs/json) · Docs: [hotapi.ai/en/docs/getting-started](https://hotapi.ai/en/docs/getting-started?ref=TG_STARTER)

## Development & Tests

```bash
pip install -e ".[dev]"
pytest
ruff check .
python -m compileall bot tests
```

## Notes

- Keep `ALLOWED_TELEGRAM_USER_IDS` set if you deploy a private bot so strangers cannot spend your API credits.
- Per-user `/model` selections are kept in memory for simplicity; swap `_user_video_models` / `_user_image_models` in `bot/handlers.py` for Redis or SQLite in multi-user production deployments.
- By default, `DEFAULT_GENERATE_AUDIO=true`. On Seedance 2.6 endpoints, generated audio tracks are checked separately by the upstream provider; set `DEFAULT_GENERATE_AUDIO=false` if you prefer silent clips and fewer post-generation rejections.
- HotAPI is intended strictly for lawful, consenting adult creative use (18+, no CSAM, no NCII).

## License

MIT — see [LICENSE](LICENSE).
