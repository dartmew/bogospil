from typing import NamedTuple

from sqlalchemy import select

from app.application.inventory import add_item_to_inventory, remove_item_from_inventory
from app.application.players import _get_or_create_player
from app.application.statuses import ShopStatus
from app.infrastructure.db import async_session
from app.infrastructure.events import publish_event
from app.infrastructure.models import InventoryItem, Item, Player


SHOP_PRICES = {'potion_hp': 150}
RARITY_MULTIPLIER = {'common': 1, 'uncommon': 2, 'rare': 4, 'epic': 8, 'legendary': 16}


class ShopOffer(NamedTuple):
    item_id: int
    key: str
    name: str
    price: int
    owned: int


class SellOffer(NamedTuple):
    item_id: int
    key: str
    name: str
    quantity: int
    price: int


class TradeResult(NamedTuple):
    status: ShopStatus
    player: Player
    item_name: str = ''
    price: int = 0


def sell_price(item: Item) -> int:
    return 10 * item.tier * RARITY_MULTIPLIER.get(item.rarity, 1)


async def get_shop_offers(vk_id: int) -> list[ShopOffer]:
    '''Товары Лавки торговца и количество каждого в инвентаре игрока.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        items = (await session.execute(
            select(Item).where(Item.key.in_(SHOP_PRICES.keys()))
        )).scalars().all()
        order = {key: pos for pos, key in enumerate(SHOP_PRICES)}
        items = sorted(items, key=lambda item: order.get(item.key, 999))
        rows = (await session.execute(
            select(InventoryItem.item_id, InventoryItem.quantity).where(
                InventoryItem.player_id == player.id,
                InventoryItem.item_id.in_([item.id for item in items]),
            )
        )).all()
        owned = {item_id: quantity for item_id, quantity in rows}
        return [
            ShopOffer(item.id, item.key, item.name, SHOP_PRICES[item.key], owned.get(item.id, 0))
            for item in items
        ]


async def get_sell_offers(vk_id: int) -> list[SellOffer]:
    '''Предметы из инвентаря, которые можно продать в лавке (цена за 1 шт.).'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        rows = (await session.execute(
            select(InventoryItem, Item)
            .join(Item, InventoryItem.item_id == Item.id)
            .where(InventoryItem.player_id == player.id)
            .order_by(Item.type, Item.name)
        )).all()
        return [
            SellOffer(inv.item_id, item.key, item.name, inv.quantity, sell_price(item))
            for inv, item in rows
        ]


async def buy_item(vk_id: int, item_id: int) -> TradeResult:
    '''Купить товар из Лавки торговца. При нехватке золота или заполненном кольце золото не списывается.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
        if item is None or item.key not in SHOP_PRICES:
            return TradeResult(ShopStatus.NOT_FOUND, player)
        price = SHOP_PRICES[item.key]
        if player.gold < price:
            return TradeResult(ShopStatus.NOT_ENOUGH_GOLD, player, item.name, price)
        if not await add_item_to_inventory(session, player.id, item):
            return TradeResult(ShopStatus.INVENTORY_FULL, player, item.name, price)
        player.gold -= price
        await session.commit()
        await publish_event('buy_shop_item', vk_id, {'item': item.key, 'price': price})
        return TradeResult(ShopStatus.OK, player, item.name, price)


async def sell_item(vk_id: int, item_id: int) -> TradeResult:
    '''Продать одну единицу предмета из инвентаря в Лавке торговца.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
        if item is None:
            return TradeResult(ShopStatus.NOT_FOUND, player)
        price = sell_price(item)
        if not await remove_item_from_inventory(session, player.id, item_id):
            return TradeResult(ShopStatus.NOT_IN_INVENTORY, player, item.name, price)
        player.gold += price
        await session.commit()
        await publish_event('sell_inventory_item', vk_id, {'item': item.key, 'price': price})
        return TradeResult(ShopStatus.OK, player, item.name, price)
