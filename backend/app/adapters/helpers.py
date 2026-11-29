from app.domain import combat
from app.infrastructure.db import async_session
from app.infrastructure.models import Player
from app.infrastructure.repositories import PlayerRepository


async def get_or_create_player(vk_id: int) -> Player:
    '''Достаёт игрока из БД или создаёт нового.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        return player


async def get_player(vk_id: int) -> Player | None:
    '''Достаёт игрока из БД (без создания).'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        return await repo.get_by_vk_id(vk_id)


def satiety_bar(satiety: int) -> str:
    '''Шкала сытости (0–100)'''
    filled = max(0, min(10, round(satiety / 10)))
    return '■' * filled + '□' * (10 - filled)


def player_status(player: Player) -> str:
    '''Строка статуса персонажа на этаже.'''
    max_hp = combat.max_hp(player.endurance, player.trauma_count)
    return (
        f'⭐  {player.reputation}\n'
        f'❤️  {player.hp}/{max_hp}\n'
        f'🍖 {satiety_bar(player.satiety)}\n'
    )