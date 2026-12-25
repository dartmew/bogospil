import random

from app.domain import game
from app.application.combat_stats import passive_hp_bonus, to_combat_stats
from app.application.players import _get_or_create_player, get_or_create_player
from app.application.statuses import ActionStatus, RestStatus
from app.domain import combat
from app.domain.engine import Combatant
from app.infrastructure.action_repository import ActionRepository
from app.infrastructure.ascent_repository import AscentRepository
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.db import async_session
from app.infrastructure.events import publish_event
from app.infrastructure.death_repository import DeathRepository
from app.infrastructure.event_repository import EventRepository
from app.infrastructure.guardian_repository import GuardianRepository
from app.infrastructure.models import Player
from app.infrastructure.repositories import PlayerRepository
from app.infrastructure.trauma_repository import TraumaRepository
from typing import NamedTuple


class ActionResult(NamedTuple):
    reason: ActionStatus | None
    player: Player
    delay: int


REST_AMBUSH_CHANCE = 0.20


def roll_rest_ambush(rng: random.Random | None = None) -> bool:
    '''Проверка шанса нападения во время отдыха.'''
    rng = rng or random
    return rng.random() < REST_AMBUSH_CHANCE


async def try_start_action(vk_id: int, satiety_cost: int = 0) -> ActionResult:
    '''Атомарная попытка начать действие. Возвращает (причина | None, player, delay).'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        if await EventRepository().is_pending(vk_id):
            return ActionResult(ActionStatus.EVENT, player, 0)
        delay = game.action_delay(player.satiety)
        if not await ActionRepository().try_claim(vk_id, delay):
            return ActionResult(ActionStatus.ACTION, player, 0)
        if satiety_cost:
            player.satiety = max(0, player.satiety - satiety_cost)
            await session.commit()
    return ActionResult(None, player, delay)


async def is_busy(vk_id: int) -> bool:
    return await ActionRepository().is_busy(vk_id)


async def set_event_pending(vk_id: int) -> None:
    await EventRepository().set_pending(vk_id)


async def clear_event_pending(vk_id: int) -> None:
    await EventRepository().clear(vk_id)


async def is_event_pending(vk_id: int) -> bool:
    return await EventRepository().is_pending(vk_id)


async def is_battling(vk_id: int) -> bool:
    return await BattleRepository().get(vk_id) is not None


async def is_ascent_offered(vk_id: int) -> bool:
    '''Ждёт ли игрока предложение подняться после победы над Хранителем.'''
    return await AscentRepository().is_pending(vk_id)


async def clear_ascent_offer(vk_id: int) -> None:
    await AscentRepository().clear(vk_id)


async def get_battle(vk_id: int) -> tuple[Player, Combatant] | None:
    '''Возвращает (player, monster) для активного боя, или None.'''
    monster = await BattleRepository().get(vk_id)
    if monster is None:
        return None
    return await get_or_create_player(vk_id), monster


async def move_up(vk_id: int) -> tuple[bool, Player]:
    '''Выше — подъём.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        moved = player.current_floor < player.max_floor
        if moved:
            player.current_floor += 1
            await session.commit()
            await AscentRepository().clear(vk_id)
            await GuardianRepository().reset(vk_id)
            await publish_event('move_up', vk_id, {'floor': player.current_floor})
        return moved, player


async def move_down(vk_id: int) -> tuple[bool, Player]:
    '''Ниже — спуск.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        moved = player.current_floor > 1
        if moved:
            player.current_floor -= 1
            await session.commit()
            await AscentRepository().clear(vk_id)
            await publish_event('move_down', vk_id, {'floor': player.current_floor})
        return moved, player


async def death_remaining(vk_id: int) -> int | None:
    return await DeathRepository().remaining(vk_id)


async def start_rest(vk_id: int) -> tuple[RestStatus, Player, int | None]:
    '''Начать отдых: DEAD | AMBUSH | RESTING.

    При полном HP delay=None — отдых бессрочный до «Прервать отдых».
    «Тихий привал» отменяет засаду.
    '''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        remaining = await DeathRepository().remaining(vk_id)
        if remaining is not None:
            return RestStatus.DEAD, player, 0
        stats = await to_combat_stats(session, player)
        max_hp = combat.max_hp(stats.endurance, player.trauma_count, stats.hp_bonus_percent)
        if not stats.passives.get('quiet_rest') and roll_rest_ambush():
            return RestStatus.AMBUSH, player, 0
        if player.hp >= max_hp:
            delay = None
        else:
            hp_pct = round(player.hp / max_hp * 100)
            delay = 5 + (100 - hp_pct) // 10
    await ActionRepository().set_busy(vk_id, delay)
    return RestStatus.RESTING, player, delay


async def complete_rest(vk_id: int) -> Player | None:
    '''Завершить отдых: восстановить HP.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            return None
        max_hp = combat.max_hp(player.endurance, player.trauma_count, await passive_hp_bonus(session, player.id))
        player.hp = max_hp
        await repo.save(player)
        await ActionRepository().clear(vk_id)
        return player


async def cancel_rest(vk_id: int) -> None:
    await ActionRepository().clear(vk_id)


async def resurrect_player(vk_id: int) -> Player | None:
    '''Воскресить: HP = 5% от максимума, сытость −30 (смерть истощает).'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None or player.hp > 0:
            return None
        max_hp = combat.max_hp(player.endurance, player.trauma_count, await passive_hp_bonus(session, player.id))
        player.hp = max(1, round(max_hp * 0.05))
        player.satiety = max(0, player.satiety - 30)
        await repo.save(player)
        return player


async def is_trauma_free_available(vk_id: int) -> bool:
    return await TraumaRepository().is_free_available(vk_id)
