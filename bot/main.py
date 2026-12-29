"""Bot entrypoint for polling Telegram updates via aiogram 3."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties

from bot.config import Settings
from bot.handlers import build_router
from bot.hotapi_client import HotAPIClient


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
    dispatcher = Dispatcher()

    async with HotAPIClient(
        settings.hotapi_api_key,
        base_url=settings.hotapi_base_url,
        request_timeout_seconds=settings.request_timeout_seconds,
        poll_interval_seconds=settings.poll_interval_seconds,
        task_timeout_seconds=settings.task_timeout_seconds,
    ) as client:
        dispatcher.include_router(build_router(client, settings))
        logging.getLogger(__name__).info(
            "Starting HotAPI Telegram bot (base_url=%s, video_model=%s, image_model=%s)",
            settings.hotapi_base_url,
            settings.default_video_model,
            settings.default_image_model,
        )
        try:
            await dispatcher.start_polling(bot)
        finally:
            await bot.session.close()


def run() -> None:
    """Synchronous console-script entrypoint."""
    asyncio.run(main())


if __name__ == "__main__":
    run()
