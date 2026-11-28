from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import Player


class PlayerRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_vk_id(self, vk_id: int) -> Player | None:
        result = await self.session.execute(select(Player).where(Player.vk_id == vk_id))
        return result.scalar_one_or_none()

    async def create(self, vk_id: int) -> Player:
        player = Player(vk_id=vk_id)
        self.session.add(player)
        await self.session.commit()
        await self.session.refresh(player)
        return player

    async def save(self, player: Player) -> None:
        await self.session.commit()