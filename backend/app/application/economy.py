from sqlalchemy import select
from typing import NamedTuple

from app.application.combat_stats import passive_hp_bonus
from app.application.players import _get_or_create_player
from app.application.statuses import BuyStatus, EatStatus, PotionStatus, TraumaStatus
from app.application.inventory import remove_item_from_inventory
from app.domain import combat
from app.infrastructure.battle_potion_repository import BattlePotionRepository
from app.infrastructure.db import async_session
from app.infrastructure.events import publish_event
from app.infrastructure.models import InventoryItem, Item, Player
from app.infrastructure.repositories import PlayerRepository
from app.infrastructure.trauma_repository import TraumaRepository


class ConsumeResult(NamedTuple):
    status: PotionStatus
    healed: int
    max_hp: int
    stat: str | None = None
    stat_value: int | None = None


class PotionResult(NamedTuple):
    status: PotionStatus
    player: Player | None
    healed: int


class PotionInfo(NamedTuple):
    item_id: int
    name: str
    quantity: int


PERMANENT_STAT_FIELDS = ('strength', 'agility', 'endurance', 'luck', 'accuracy')


async def eat_food(vk_id: int) -> tuple[EatStatus, Player]:
    '''Поесть: −15 золота, полная сытость. Возвращает (статус, player): EatStatus.FULL | NO_GOLD | OK.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        if player.satiety >= 100:
            return EatStatus.FULL, player
        if player.gold < 15:
            return EatStatus.NO_GOLD, player
        player.gold -= 15
        player.satiety = 100
        await session.commit()
        await publish_event('eat', vk_id, {'status': 'ok'})
        return EatStatus.OK, player


async def buy_stat(vk_id: int, stat_field: str) -> tuple[BuyStatus, Player]:
    '''Покупка +1 к первичной стате за репутацию. Цена растёт навсегда (счётчик покупок).
    Возвращает (статус, player): BuyStatus.OK | NO_REPUTATION.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        purchases = getattr(player, stat_field + '_purchases')
        price = (purchases + 1) * 50
        if player.reputation < price:
            return BuyStatus.NO_REPUTATION, player
        player.reputation -= price
        setattr(player, stat_field, getattr(player, stat_field) + 1)
        setattr(player, stat_field + '_purchases', purchases + 1)
        await session.commit()
        await publish_event('buy_stat', vk_id, {'stat': stat_field})
        return BuyStatus.OK, player


async def remove_trauma(vk_id: int) -> tuple[TraumaStatus, Player]:
    '''Снять все травмы: раз в 12 часов бесплатно, иначе за 50 репутации.
    Возвращает (статус, player): TraumaStatus.FREE | PAID | NO_TRAUMA | NO_REPUTATION.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        if player.trauma_count <= 0:
            return TraumaStatus.NO_TRAUMA, player
        if await TraumaRepository().is_free_available(vk_id):
            player.trauma_count = 0
            player.hp = combat.max_hp(player.endurance, 0, await passive_hp_bonus(session, player.id))
            await session.commit()
            await TraumaRepository().mark_free_used(vk_id)
            await publish_event('remove_trauma', vk_id, {'status': 'free'})
            return TraumaStatus.FREE, player
        if player.reputation < 50:
            return TraumaStatus.NO_REPUTATION, player
        player.reputation -= 50
        player.trauma_count = 0
        player.hp = combat.max_hp(player.endurance, 0, await passive_hp_bonus(session, player.id))
        await session.commit()
        await publish_event('remove_trauma', vk_id, {'status': 'paid'})
        return TraumaStatus.PAID, player


async def get_potions(vk_id: int) -> list[PotionInfo]:
    '''Зелья (consumable) в инвентаре игрока.'''
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            return []
        rows = (await session.execute(
            select(InventoryItem, Item)
            .join(Item, InventoryItem.item_id == Item.id)
            .where(InventoryItem.player_id == player.id, Item.type == 'consumable')
        )).all()
        # В боевом списке — только лечащие зелья; Небесное ядро съедается вне боя.
        return [
            PotionInfo(inv.item_id, item.name, inv.quantity)
            for inv, item in rows
            if 'heal_percent' in (item.effects or {})
        ]


async def consume_item(session, player: Player, item_id: int, stat: str | None = None) -> ConsumeResult:
    '''Использовать расходник из инвентаря. Возвращает (статус, вылечено, max_hp).'''
    item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
    if item is None or item.type != 'consumable':
        return ConsumeResult(PotionStatus.NO_ITEM, 0, 0)

    effects = item.effects or {}
    max_hp = combat.max_hp(player.endurance, player.trauma_count, await passive_hp_bonus(session, player.id))

    if 'permanent_stat' in effects:
        if stat is None:
            return ConsumeResult(PotionStatus.NEED_STAT_CHOICE, 0, max_hp)
        if stat not in PERMANENT_STAT_FIELDS:
            return ConsumeResult(PotionStatus.INVALID_STAT, 0, max_hp)
        if not await remove_item_from_inventory(session, player.id, item_id):
            return ConsumeResult(PotionStatus.NO_ITEM, 0, max_hp)
        new_value = getattr(player, stat) + int(effects['permanent_stat'])
        setattr(player, stat, new_value)
        await session.commit()
        return ConsumeResult(PotionStatus.OK, 0, max_hp, stat=stat, stat_value=new_value)

    healed = 0
    if 'heal_percent' in effects:
        heal = round(max_hp * effects['heal_percent'] / 100)
        healed = max(0, min(heal, max_hp - player.hp))
        player.hp = min(player.hp + heal, max_hp)

    if not await remove_item_from_inventory(session, player.id, item_id):
        return ConsumeResult(PotionStatus.NO_ITEM, 0, 0)

    await session.commit()
    return ConsumeResult(PotionStatus.OK, healed, max_hp)


async def use_potion(vk_id: int, item_id: int) -> PotionResult:
    '''Использовать зелье по item_id (бот, лимит «одно за ход»).'''
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            return PotionResult(PotionStatus.NO_PLAYER, None, 0)

        if await BattlePotionRepository().is_used(vk_id):
            return PotionResult(PotionStatus.ALREADY_USED, player, 0)

        r = await consume_item(session, player, item_id)
        if r.status == PotionStatus.OK:
            await BattlePotionRepository().mark_used(vk_id)
        return PotionResult(r.status, player, r.healed)
