import asyncio
import logging

logging.basicConfig(level=logging.INFO)

from app.adapters.bot import bot
from app.adapters import handlers  # noqa: F401 — регистрирует обработчики


async def main() -> None:
    await bot.run_polling()


if __name__ == '__main__':
    asyncio.run(main())