"""Bot entrypoint supporting polling or optional webhook mode via aiogram 3."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommandScopeDefault
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from bot.config import Settings
from bot.handlers import build_router, get_bot_commands
from bot.hotapi_client import HotAPIClient
from bot.middlewares import AccessAndConcurrencyMiddleware
from bot.quota import QuotaStore, SQLiteQuotaStore, UnlimitedQuotaStore

logger = logging.getLogger(__name__)


def build_storage(settings: Settings) -> BaseStorage:
    """Create `RedisStorage` when `REDIS_URL` is configured, else `MemoryStorage`."""
    if not settings.redis_url:
        return MemoryStorage()
    try:
        from aiogram.fsm.storage.redis import RedisStorage  # type: ignore[import-not-found]

        storage = RedisStorage.from_url(settings.redis_url)
        logger.info("Using RedisStorage for FSM state")
        return storage
    except Exception as exc:
        logger.warning(
            "Could not initialize RedisStorage (%s); falling back to MemoryStorage",
            exc,
        )
        return MemoryStorage()


def build_quota_store(settings: Settings) -> QuotaStore:
    """Create `SQLiteQuotaStore` when `QUOTA_DB_PATH` is set, else `UnlimitedQuotaStore`."""
    if not settings.quota_db_path:
        return UnlimitedQuotaStore()
    logger.info(
        "Using SQLiteQuotaStore (path=%s, daily_limit=%d, initial_credits=%d)",
        settings.quota_db_path,
        settings.quota_daily_limit,
        settings.quota_initial_credits,
    )
    return SQLiteQuotaStore(
        settings.quota_db_path,
        initial_credits=settings.quota_initial_credits,
        daily_limit=settings.quota_daily_limit,
    )


async def register_bot_commands(bot: Bot, default_lang: str) -> None:
    """Register localized slash-command menus with Telegram."""
    await bot.set_my_commands(get_bot_commands(default_lang), scope=BotCommandScopeDefault())
    await bot.set_my_commands(get_bot_commands("en"), language_code="en")
    await bot.set_my_commands(get_bot_commands("ru"), language_code="ru")


async def _run_webhook(bot: Bot, dispatcher: Dispatcher, settings: Settings) -> None:
    assert settings.webhook_url is not None
    full_webhook_url = f"{settings.webhook_url.rstrip('/')}{settings.webhook_path}"

    async def on_startup() -> None:
        await register_bot_commands(bot, settings.bot_lang)
        await bot.set_webhook(full_webhook_url, secret_token=settings.webhook_secret)
        logger.info("Webhook registered at %s", full_webhook_url)

    async def on_shutdown() -> None:
        await bot.delete_webhook(drop_pending_updates=False)

    dispatcher.startup.register(on_startup)
    dispatcher.shutdown.register(on_shutdown)

    app = web.Application()
    handler = SimpleRequestHandler(
        dispatcher=dispatcher,
        bot=bot,
        secret_token=settings.webhook_secret,
    )
    handler.register(app, path=settings.webhook_path)
    setup_application(app, dispatcher, bot=bot)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host=settings.webhook_host, port=settings.webhook_port)
    await site.start()
    logger.info(
        "Webhook server listening on %s:%d%s",
        settings.webhook_host,
        settings.webhook_port,
        settings.webhook_path,
    )
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


async def main() -> None:
    settings = Settings.from_env()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    bot = Bot(
        token=settings.telegram_bot_token,
        default=DefaultBotProperties(parse_mode=None),
    )
    storage = build_storage(settings)
    dispatcher = Dispatcher(storage=storage)
    quota_store = build_quota_store(settings)
    middleware = AccessAndConcurrencyMiddleware(
        allowed_user_ids=settings.allowed_user_ids,
        default_lang=settings.bot_lang,
    )

    async with HotAPIClient(
        settings.hotapi_api_key,
        base_url=settings.hotapi_base_url,
        request_timeout_seconds=settings.request_timeout_seconds,
        poll_interval_seconds=settings.poll_interval_seconds,
        task_timeout_seconds=settings.task_timeout_seconds,
    ) as client:
        router = build_router(client, settings, quota=quota_store)
        router.message.middleware(middleware)
        router.callback_query.middleware(middleware)
        dispatcher.include_router(router)

        logger.info(
            "Starting HotAPI Telegram bot (lang=%s, video_model=%s, image_model=%s, mode=%s)",
            settings.bot_lang,
            settings.default_video_model,
            settings.default_image_model,
            "webhook" if settings.webhook_url else "polling",
        )
        try:
            if settings.webhook_url:
                await _run_webhook(bot, dispatcher, settings)
            else:
                await register_bot_commands(bot, settings.bot_lang)
                await dispatcher.start_polling(bot)
        finally:
            await quota_store.close()
            await dispatcher.storage.close()
            await bot.session.close()


def run() -> None:
    """Synchronous console-script entrypoint."""
    asyncio.run(main())


if __name__ == "__main__":
    run()
