from dataclasses import dataclass

from sqlalchemy import select
import random

from app.application import game
from app.domain import combat
from app.domain.engine import AttackResult, Combatant, PlayerStats
from app.domain.events import ALL_EVENTS, EventResult
from app.domain.monster import Archetype as DomainArchetype
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.db import async_session
from app.infrastructure.models import Archetype as ORMArchetype, Player
from app.infrastructure.repositories import PlayerRepository
from app.infrastructure.death_repository import DeathRepository
from app.infrastructure.event_repository import EventRepository

EVENTS_BY_KEY = {cls.key: cls for cls in ALL_EVENTS}


@dataclass
class BattleTurn:
    '''Исход одного хода в бою.'''
    player: Player
    monster: Combatant | None
    player_hit: AttackResult
    monster_hit: AttackResult | None
    victory: bool = False
    defeat: bool = False
    fled: bool = False
    trophies: int = 0
    reputation: int = 0


def to_player_stats(player: Player) -> PlayerStats:
    return PlayerStats(
        strength=player.strength,
        agility=player.agility,
        endurance=player.endurance,
        luck=player.luck,
        accuracy=player.accuracy,
        hp=player.hp,
        trauma_count=player.trauma_count,
    )


def to_domain_archetype(a: ORMArchetype) -> DomainArchetype:
    return DomainArchetype(
        key=a.key, name=a.name,
        hp_mod=a.hp_mod, damage_mod=a.damage_mod,
        armor_mod=a.armor_mod, agility_mod=a.agility_mod,
        accuracy_mod=a.accuracy_mod,
    )


async def get_or_create_player(vk_id: int) -> Player:
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        return player


async def get_player(vk_id: int) -> Player | None:
    async with async_session() as session:
        repo = PlayerRepository(session)
        return await repo.get_by_vk_id(vk_id)


async def move_up(vk_id: int) -> tuple[bool, Player]:
    '''Выше — подъём. Возвращает (поднялся?, player).'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        moved = player.current_floor < player.max_floor
        if moved:
            player.current_floor += 1
            await repo.save(player)
        return moved, player


async def move_down(vk_id: int) -> tuple[bool, Player]:
    '''Ниже — спуск. Возвращает (спустился?, player).'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        moved = player.current_floor > 1
        if moved:
            player.current_floor -= 1
            await repo.save(player)
        return moved, player


async def resolve_and_apply(vk_id: int, event_key: str, option_index: int) -> tuple[EventResult, Player]:
    '''Применить исход не-боевого события. Возвращает (result, player).'''
    event = EVENTS_BY_KEY[event_key]()
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        result, new_gold, new_hp = game.resolve_event(
            to_player_stats(player), player.gold, event, option_index,
        )
        player.gold = new_gold
        player.hp = new_hp
        await repo.save(player)
    return result, player


async def _generate_monster(vk_id: int) -> tuple[Player, Combatant]:
    player = await get_or_create_player(vk_id)
    if random.random() < 0.1:
        monster = game.start_guardian_battle(player.current_floor)
    else:
        async with async_session() as session:
            orm_archetypes = list((await session.execute(select(ORMArchetype))).scalars().all())
            monster = game.start_battle(player.current_floor, [to_domain_archetype(a) for a in orm_archetypes])
    return player, monster


async def start_battle_from_event(vk_id: int) -> tuple[Player, Combatant]:
    '''Сражаться: начать бой.'''
    player, monster = await _generate_monster(vk_id)
    await BattleRepository().save(vk_id, monster)
    return player, monster


async def try_sneak(vk_id: int) -> tuple[bool, Player, Combatant]:
    '''Прокрасться. Возвращает (успех, player, monster).'''
    player, monster = await _generate_monster(vk_id)
    success = game.try_sneak(to_player_stats(player), monster)
    if not success:
        await BattleRepository().save(vk_id, monster)
    return success, player, monster


async def do_attack(vk_id: int) -> BattleTurn:
    '''Атаковать — обмен ударами.'''
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)

        if monster is None:
            return BattleTurn(player=player, monster=None, player_hit=AttackResult(False, 0, False), monster_hit=None)

        stats = to_player_stats(player)
        player_hit, new_monster_hp = game.player_attack(stats, monster)
        monster.hp = new_monster_hp

        if monster.hp <= 0:
            await battle_repo.delete(vk_id)
            multiplier = 5 if monster.is_guardian else 1
            trophies = (1 + player.current_floor // 2) * multiplier
            rep = (2 + player.current_floor) * multiplier
            if monster.is_guardian:
                player.max_floor = player.current_floor + 1
            player.trophies += trophies
            player.reputation += rep
            await repo.save(player)
            return BattleTurn(player, monster, player_hit, None, victory=True, trophies=trophies, reputation=rep)

        monster_hit, new_player_hp = game.monster_attack(stats, monster)
        player.hp = new_player_hp

        if player.hp <= 0:
            await battle_repo.delete(vk_id)
            player.trauma_count += 1
            player.hp = 0
            await repo.save(player)
            await DeathRepository().mark_death(vk_id)
            return BattleTurn(player, monster, player_hit, monster_hit, defeat=True)

        await repo.save(player)
        await battle_repo.save(vk_id, monster)
        return BattleTurn(player, monster, player_hit, monster_hit)


async def do_flee(vk_id: int) -> BattleTurn:
    '''Побег — попытка сбежать.'''
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)

        if monster is None:
            return BattleTurn(player=player, monster=None, player_hit=AttackResult(False, 0, False), monster_hit=None)

        if game.try_flee(to_player_stats(player), monster):
            await battle_repo.delete(vk_id)
            return BattleTurn(player, None, AttackResult(False, 0, False), None, fled=True)

        monster_hit, new_player_hp = game.monster_attack(to_player_stats(player), monster)
        player.hp = new_player_hp

        if player.hp <= 0:
            await battle_repo.delete(vk_id)
            player.trauma_count += 1
            player.hp = 0
            await repo.save(player)
            await DeathRepository().mark_death(vk_id)
            return BattleTurn(player, monster, AttackResult(False, 0, False), monster_hit, defeat=True)

        await repo.save(player)
        await battle_repo.save(vk_id, monster)
        return BattleTurn(player, monster, AttackResult(False, 0, False), monster_hit)


async def death_remaining(vk_id: int) -> int | None:
    '''Осталось секунд «мёртвости», или None.'''
    return await DeathRepository().remaining(vk_id)


async def rest_player(vk_id: int) -> tuple[str, Player]:
    '''Отдых: воскрешает после смерти (если блок истёк) или восстанавливает HP.
    Возвращает (статус, player): 'dead' | 'full' | 'rested'.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)

        remaining = await DeathRepository().remaining(vk_id)
        if remaining is not None:
            return 'dead', player

        max_hp = combat.max_hp(player.endurance, player.trauma_count)
        if player.hp >= max_hp:
            return 'full', player

        player.hp = max_hp
        player.satiety = min(100, player.satiety + 30)
        await repo.save(player)
        return 'rested', player


async def resurrect_player(vk_id: int) -> Player | None:
    '''Воскресить: если мёртв (HP=0), восстановить HP. Возвращает player или None.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None or player.hp > 0:
            return None
        player.hp = combat.max_hp(player.endurance, player.trauma_count)
        await repo.save(player)
        return player


async def can_research(vk_id: int) -> tuple[str | None, Player]:
    '''Проверка перед «Исследовать»: возвращает (причина_блока | None, player).'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        if await EventRepository().is_pending(vk_id):
            return 'busy', player
        if player.satiety < 5:
            return 'hungry', player
        player.satiety = max(0, player.satiety - 5)
        await repo.save(player)
        return None, player


async def set_event_pending(vk_id: int) -> None:
    await EventRepository().set_pending(vk_id)


async def clear_event_pending(vk_id: int) -> None:
    await EventRepository().clear(vk_id)


async def is_battling(vk_id: int) -> bool:
    return await BattleRepository().get(vk_id) is not None
