import asyncio

from sqlalchemy import select

from app.application.services import get_or_create_player
from app.infrastructure.db import async_session
from app.infrastructure.models import Item, InventoryItem

DEV_VK_ID = 858864694


async def main():
    player = await get_or_create_player(DEV_VK_ID)
    async with async_session() as session:
        book = (await session.execute(select(Item).where(Item.key == 'book_power_strike'))).scalar_one()
        session.add(InventoryItem(player_id=player.id, item_id=book.id, quantity=1))
        await session.commit()
    print('Книга «Сильный удар» выдана.')


asyncio.run(main())