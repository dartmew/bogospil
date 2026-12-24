import random
from typing import NamedTuple

from sqlalchemy import select

from app.application.inventory import add_item_to_inventory
from app.application.players import _get_or_create_player
from app.application.statuses import SmeltStatus
from app.infrastructure.db import async_session
from app.infrastructure.models import InventoryItem, Item, Player


SMELT_CORE_KEY = 'beast_core'
SMELT_RESULT_KEY = 'heavenly_core'
SMELT_CORE_COST = 50
SMELT_SUCCESS_CHANCE = 0.30
SMELT_REBATE = 40          # при провале 40 ядер возвращаются, 10 теряются


class SmeltResult(NamedTuple):
    status: SmeltStatus
    success: bool
    consumed: int
    returned: int
    gained: int
    remaining_cores: int
    player: Player


async def get_beast_core_count(vk_id: int) -> int:
    '''Сколько Ядер зверя у игрока (для экрана Алхимической печи).'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        count = (await session.execute(
            select(InventoryItem.quantity)
            .join(Item, InventoryItem.item_id == Item.id)
            .where(InventoryItem.player_id == player.id, Item.key == SMELT_CORE_KEY)
        )).scalar_one_or_none()
        return count or 0


async def smelt_beast_cores(vk_id: int, rng: random.Random | None = None) -> SmeltResult:
    '''Алхимическая печь: 50 Ядер зверя → шанс 30% получить Небесное ядро.

    При провале теряется 10 ядер, 40 возвращаются. Если результат не помещается
    в инвентарь, сессия закрывается без commit — ядра не тратятся.
    '''
    rng = rng or random.Random()
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        core = (await session.execute(select(Item).where(Item.key == SMELT_CORE_KEY))).scalar_one_or_none()
        inv = None
        if core is not None:
            inv = (await session.execute(
                select(InventoryItem).where(
                    InventoryItem.player_id == player.id,
                    InventoryItem.item_id == core.id,
                )
            )).scalar_one_or_none()
        have = inv.quantity if inv is not None else 0
        if core is None or inv is None or have < SMELT_CORE_COST:
            return SmeltResult(SmeltStatus.NOT_ENOUGH_CORES, False, 0, 0, 0, have, player)

        inv.quantity -= SMELT_CORE_COST
        success = rng.random() < SMELT_SUCCESS_CHANCE
        if success:
            result_item = (await session.execute(
                select(Item).where(Item.key == SMELT_RESULT_KEY)
            )).scalar_one_or_none()
            if result_item is None:
                return SmeltResult(SmeltStatus.NO_RECIPE, False, 0, 0, 0, have, player)
            if not await add_item_to_inventory(session, player.id, result_item):
                return SmeltResult(SmeltStatus.INVENTORY_FULL, False, 0, 0, 0, have, player)
            returned = 0
            gained = 1
        else:
            inv.quantity += SMELT_REBATE
            returned = SMELT_REBATE
            gained = 0

        remaining = inv.quantity
        if remaining == 0:
            await session.delete(inv)
        await session.commit()
        return SmeltResult(SmeltStatus.OK, success, SMELT_CORE_COST, returned, gained, remaining, player)
