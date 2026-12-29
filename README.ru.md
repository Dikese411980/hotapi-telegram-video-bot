# HotAPI Telegram AI Video & Image Bot — шаблон бота

Минимальный, готовый к запуску шаблон Telegram-бота на **Python 3.11+ и `aiogram 3`** для генерации **видео по тексту (T2V)**, **видео по фото (I2V)** и **изображений по тексту (T2I)** через [HotAPI](https://hotapi.ai/ru?ref=TG_STARTER).

> English version: [README.md](README.md)

## Почему HotAPI для Telegram-ботов

- **Оплата USDT (TRC-20 / TON / BSC)** — 0% комиссия платформы, без зарубежной карты
- **Без KYC** — достаточно создать аккаунт и выпустить API-ключ `hk_live_...`
- **Пополнение от $10** (`1 000 кредитов = $1`), кредиты **не сгорают**, без подписок
- **100% автоматический возврат за неудачные задачи** — вы платите только за успешные генерации
- **Актуальные модели без лишних ограничений** (18+, строгий запрет CSAM и NCII):
  - Видео (T2V / I2V): `seedance-2.6-flash-spicy`, `seedance-2.6-spicy`, `w3.0-spicy`, `happywan-unrestricted-spicy`
  - Изображения (T2I): `seedream-5.5-spicy`, `z-image-spicy-pro`

## Быстрый старт

### 1. Получите токены

1. Создайте бота в [@BotFather](https://t.me/BotFather) и скопируйте `TELEGRAM_BOT_TOKEN`.
2. Получите API-ключ в личном кабинете [HotAPI](https://hotapi.ai/ru?ref=TG_STARTER) (`Dashboard → API keys`, формат `hk_live_...`).

### 2. Настройте `.env`

```bash
git clone https://github.com/Dikese411980/hotapi-telegram-video-bot.git
cd hotapi-telegram-video-bot
cp .env.example .env
# Укажите TELEGRAM_BOT_TOKEN и HOTAPI_API_KEY
```

### 3a. Локальный запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

### 3b. Запуск через Docker Compose

```bash
docker compose up --build -d
docker compose logs -f
```

## Команды бота

| Команда | Что делает |
| --- | --- |
| `/start`, `/help` | Справка и текущие модели по умолчанию |
| `/video <промпт>` | Генерация видео по тексту и отправка MP4 в чат |
| `/image <промпт>` | Генерация изображения по тексту и отправка PNG в чат |
| *Отправить фото с подписью* | Загрузка через `POST /v1/uploads` и анимация (image-to-video) |
| `/models` | Список доступных моделей видео и изображений |
| `/model <slug>` | Выбор активной модели для текущего пользователя |
| `/balance` | Проверка остатка кредитов (`GET /v1/balance`) |

## Используемые эндпоинты HotAPI

- Авторизация: `Authorization: Bearer <HOTAPI_API_KEY>`
- Базовый URL: `https://api.hotapi.ai`
- Видео:
  - `POST /v1/seedance-2.6-flash-spicy/text-to-video` и `/image-to-video` (`480p`, `720p`, `1080p`; `4–30s`)
  - `POST /v1/seedance-2.6-spicy/text-to-video` и `/image-to-video` (`720p`, `1080p`, `4k`; `4–30s`)
  - `POST /v1/w3.0-spicy/text-to-video` и `/image-to-video` (`480p`, `720p`, `1080p`; `2–30s`)
  - `POST /v1/happywan-unrestricted-spicy/text-to-video` и `/image-to-video` (`480p`, `720p`, `1080p`; `2–15s`)
- Изображения:
  - `POST /v1/seedream-5.5-spicy/text-to-image` (`1K`, `1.5K`, `2K`, `4K`)
  - `POST /v1/z-image-spicy-pro` (`width` / `height` `256–2560`)
- Загрузка фото: `POST /v1/uploads` (`multipart/form-data`, поле `file`)
- Опрос статуса: `GET /v1/tasks/{id}` (активные: `pending`, `queued`, `processing`; финальные: `succeeded`, `failed`, `cancelled`, `expired`)
- Баланс: `GET /v1/balance`

Спецификация OpenAPI: [api.hotapi.ai/docs/json](https://api.hotapi.ai/docs/json) · Документация: [hotapi.ai/ru/docs/getting-started](https://hotapi.ai/ru/docs/getting-started?ref=TG_STARTER)

## Полезные детали

- **Защита бюджета:** укажите `ALLOWED_TELEGRAM_USER_IDS` в `.env`, если бот личный, чтобы посторонние не тратили ваши кредиты.
- **Идемпотентность:** на каждый запрос отправляется `Idempotency-Key`, а при `429` клиент учитывает заголовок `Retry-After`.
- **Аудиодорожка:** по умолчанию `DEFAULT_GENERATE_AUDIO=true`. Если видео нужно без звука (и чтобы избежать отклонения аудиодорожки провайдером на моделях Seedance 2.6), задайте `DEFAULT_GENERATE_AUDIO=false`.
- **Тесты и проверки:**
  ```bash
  pip install -e ".[dev]"
  pytest
  ruff check .
  python -m compileall bot tests
  ```

## Лицензия

MIT — см. [LICENSE](LICENSE).
