import asyncio
import logging

logging.basicConfig(level=logging.INFO)

from app.adapters.bot import bot
from app.adapters import handlers  # noqa: F401


async def main() -> None:
    try:
        await bot.run_polling()
    except (KeyboardInterrupt, asyncio.CancelledError):
        logging.info('Бот остановлен.')


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass