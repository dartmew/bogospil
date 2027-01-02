from sqlalchemy import select
from typing import NamedTuple

from app.application.combat_stats import max_hp_for
from app.application.food import (
    FOOD_BY_KEY, FOOD_BUFF_DURATION, FOOD_COOLDOWN_DURATION, ActiveFoodBuff, FoodOffer,
    active_food_buff, food_cooldown_remaining, utc_now,
)
from app.application.players import _get_or_create_player
from app.application.statuses import (
    BuyStatus, EatStatus, PotionStatus, RingUpgradeStatus, SkillSlotStatus, TraumaStatus,
)
from app.application.inventory import (
    next_ring_upgrade_price, remove_item_from_inventory, ring_capacity,
)
from app.application.skills import (
    ACTIVE_SKILL_SLOT_PRICE, PURCHASABLE_ACTIVE_SKILL_SLOTS, ensure_skill_slots,
    next_passive_slot_index, next_passive_slot_price, skill_slot_counts,
)
from app.infrastructure.battle_state_repository import BattleStateRepository
from app.infrastructure.db import async_session
from app.infrastructure.events import publish_event
from app.infrastructure.models import InventoryItem, Item, Player, SkillSlot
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


class TavernView(NamedTuple):
    player: Player
    active_buff: ActiveFoodBuff | None
    cooldown_seconds: int
    max_hp: int


class FoodResult(NamedTuple):
    status: EatStatus
    player: Player
    meal: FoodOffer | None
    healed: int = 0
    buff: ActiveFoodBuff | None = None
    cooldown_seconds: int = 0


class RingUpgradeResult(NamedTuple):
    status: RingUpgradeStatus
    player: Player
    price: int
    old_capacity: int
    new_capacity: int


class GuildView(NamedTuple):
    player: Player
    active_slots: int
    passive_slots: int
    next_passive_slot_price: int


class SkillSlotPurchaseResult(NamedTuple):
    status: SkillSlotStatus
    player: Player
    slot_type: str
    price: int
    new_slot_index: int | None = None


class StatBuyResult(NamedTuple):
    status: BuyStatus
    player: Player
    reputation_price: int
    gold_price: int


PERMANENT_STAT_FIELDS = ('strength', 'agility', 'endurance', 'concentration')
REPUTATION_STAT_FIELDS = ('strength', 'agility', 'endurance', 'concentration')
STAT_POTION_REPUTATION_STEP = 50
STAT_POTION_GOLD_MULTIPLIER = 10


def stat_potion_prices(purchases: int) -> tuple[int, int]:
    '''Цены следующего зелья: репутация 50 × n и золото в 10 раз больше.'''
    reputation_price = (purchases + 1) * STAT_POTION_REPUTATION_STEP
    return reputation_price, reputation_price * STAT_POTION_GOLD_MULTIPLIER


async def get_tavern_view(vk_id: int) -> TavernView:
    '''Меню Трактира: игрок, активный бафф и остаток общего КД особых блюд.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        now = utc_now()
        return TavernView(
            player, active_food_buff(player, now), food_cooldown_remaining(player, now),
            await max_hp_for(session, player),
        )


async def eat_food(vk_id: int, meal_key: str = 'simple_meal') -> FoodResult:
    '''Купить блюдо в Трактире: списание, лечение, сытость и, для особых, бафф/КД.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        offer = FOOD_BY_KEY.get(meal_key)
        if offer is None:
            return FoodResult(EatStatus.NOT_FOUND, player, None)
        now = utc_now()
        if offer.special:
            cooldown = food_cooldown_remaining(player, now)
            if cooldown > 0:
                return FoodResult(
                    EatStatus.COOLDOWN, player, offer,
                    buff=active_food_buff(player, now), cooldown_seconds=cooldown,
                )
        elif player.satiety >= 100:
            return FoodResult(EatStatus.FULL, player, offer)
        if player.gold < offer.price:
            return FoodResult(EatStatus.NO_GOLD, player, offer)

        hp_before = player.hp
        player.gold -= offer.price
        player.satiety = 100
        if offer.special and offer.stat:
            player.food_buff_stat = offer.stat
            player.food_buff_until = now + FOOD_BUFF_DURATION
            player.food_cooldown_until = now + FOOD_COOLDOWN_DURATION
        max_hp = await max_hp_for(session, player)
        player.hp = max_hp
        healed = max(0, max_hp - hp_before)
        await session.commit()
        buff = active_food_buff(player, now)
        cooldown = food_cooldown_remaining(player, now)
        await publish_event('eat', vk_id, {
            'status': 'ok', 'food': offer.key, 'healed': healed,
        })
        return FoodResult(EatStatus.OK, player, offer, healed, buff, cooldown)


async def buy_ring_upgrade(vk_id: int) -> RingUpgradeResult:
    '''Расширить Пространственное кольцо на +6 ячеек за удваивающуюся цену.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        price = next_ring_upgrade_price(player)
        old_capacity = ring_capacity(player)
        if player.gold < price:
            return RingUpgradeResult(
                RingUpgradeStatus.NO_GOLD, player, price, old_capacity, old_capacity,
            )
        player.gold -= price
        player.ring_upgrades += 1
        new_capacity = ring_capacity(player)
        await session.commit()
        await publish_event('ring_upgrade', vk_id, {
            'level': player.ring_upgrades, 'capacity': new_capacity, 'price': price,
        })
        return RingUpgradeResult(
            RingUpgradeStatus.OK, player, price, old_capacity, new_capacity,
        )


async def get_guild_view(vk_id: int) -> GuildView:
    '''Зал Секты: игрок, открытые слоты техник и цена следующего пассивного.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        await ensure_skill_slots(session, player.id)
        active_slots, passive_slots = await skill_slot_counts(session, player.id)
        return GuildView(player, active_slots, passive_slots, next_passive_slot_price(passive_slots))


async def buy_active_skill_slot(vk_id: int) -> SkillSlotPurchaseResult:
    '''Разово открыть второй активный слот за 25 000 золота. Третий не продаётся.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        await ensure_skill_slots(session, player.id)
        active_slots, _ = await skill_slot_counts(session, player.id)
        price = ACTIVE_SKILL_SLOT_PRICE
        if active_slots >= PURCHASABLE_ACTIVE_SKILL_SLOTS:
            return SkillSlotPurchaseResult(
                SkillSlotStatus.ACTIVE_SLOT_ALREADY_OPEN, player, 'active', price,
            )
        if player.gold < price:
            return SkillSlotPurchaseResult(SkillSlotStatus.NOT_ENOUGH_GOLD, player, 'active', price)
        player.gold -= price
        new_index = 1
        session.add(SkillSlot(player_id=player.id, slot_type='active', slot_index=new_index))
        await session.commit()
        await publish_event('buy_skill_slot', vk_id, {
            'slot_type': 'active', 'slot_index': new_index, 'price': price,
        })
        return SkillSlotPurchaseResult(
            SkillSlotStatus.OK, player, 'active', price, new_index,
        )


async def buy_passive_skill_slot(vk_id: int) -> SkillSlotPurchaseResult:
    '''Открыть следующий пассивный слот; цена 25 000 × 2^n, без верхнего лимита.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        await ensure_skill_slots(session, player.id)
        _, passive_slots = await skill_slot_counts(session, player.id)
        price = next_passive_slot_price(passive_slots)
        if player.gold < price:
            return SkillSlotPurchaseResult(
                SkillSlotStatus.NOT_ENOUGH_GOLD, player, 'passive', price,
            )
        player.gold -= price
        new_index = await next_passive_slot_index(session, player.id)
        session.add(SkillSlot(player_id=player.id, slot_type='passive', slot_index=new_index))
        await session.commit()
        await publish_event('buy_skill_slot', vk_id, {
            'slot_type': 'passive', 'slot_index': new_index, 'price': price,
        })
        return SkillSlotPurchaseResult(
            SkillSlotStatus.OK, player, 'passive', price, new_index,
        )


async def buy_stat(vk_id: int, stat_field: str) -> StatBuyResult:
    '''Покупка +1 к стате за репутацию и золото. Обе цены растут навсегда (счётчик покупок).'''
    if stat_field not in REPUTATION_STAT_FIELDS:
        raise ValueError(f'Неизвестный стат для покупки за репутацию: {stat_field}')
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        purchases = getattr(player, stat_field + '_purchases')
        reputation_price, gold_price = stat_potion_prices(purchases)
        if player.reputation < reputation_price:
            return StatBuyResult(BuyStatus.NO_REPUTATION, player, reputation_price, gold_price)
        if player.gold < gold_price:
            return StatBuyResult(BuyStatus.NO_GOLD, player, reputation_price, gold_price)
        player.reputation -= reputation_price
        player.gold -= gold_price
        setattr(player, stat_field, getattr(player, stat_field) + 1)
        setattr(player, stat_field + '_purchases', purchases + 1)
        await session.commit()
        await publish_event('buy_stat', vk_id, {
            'stat': stat_field, 'reputation_price': reputation_price, 'gold_price': gold_price,
        })
        return StatBuyResult(BuyStatus.OK, player, reputation_price, gold_price)


async def remove_trauma(vk_id: int) -> tuple[TraumaStatus, Player]:
    '''Снять все травмы: раз в 12 часов бесплатно, иначе за 50 репутации.
    Возвращает (статус, player): TraumaStatus.FREE | PAID | NO_TRAUMA | NO_REPUTATION.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        if player.trauma_count <= 0:
            return TraumaStatus.NO_TRAUMA, player
        if await TraumaRepository().is_free_available(vk_id):
            player.trauma_count = 0
            player.hp = await max_hp_for(session, player)
            await session.commit()
            await TraumaRepository().mark_free_used(vk_id)
            await publish_event('remove_trauma', vk_id, {'status': 'free'})
            return TraumaStatus.FREE, player
        if player.reputation < 50:
            return TraumaStatus.NO_REPUTATION, player
        player.reputation -= 50
        player.trauma_count = 0
        player.hp = await max_hp_for(session, player)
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
    max_hp = await max_hp_for(session, player)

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
    '''Использовать зелье в бою: это одно небоевое действие за ход.'''
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            return PotionResult(PotionStatus.NO_PLAYER, None, 0)

        if await BattleStateRepository().is_noncombat_used(vk_id):
            return PotionResult(PotionStatus.ALREADY_USED, player, 0)

        r = await consume_item(session, player, item_id)
        if r.status == PotionStatus.OK:
            await BattleStateRepository().mark_noncombat_used(vk_id)
        return PotionResult(r.status, player, r.healed)
