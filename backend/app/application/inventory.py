from sqlalchemy import func, select

from app.infrastructure.models import InventoryItem, Item, Player


INVENTORY_CAPACITY = 10
RING_UPGRADE_CAPACITY_BONUS = 6
RING_UPGRADE_BASE_PRICE = 5000


def ring_capacity_from_upgrades(upgrades: int) -> int:
    return INVENTORY_CAPACITY + RING_UPGRADE_CAPACITY_BONUS * max(0, upgrades or 0)


def ring_capacity(player: Player) -> int:
    '''Текущая вместимость Пространственного кольца игрока.'''
    return ring_capacity_from_upgrades(getattr(player, 'ring_upgrades', 0))


def next_ring_upgrade_price(player: Player) -> int:
    '''Цена следующего расширения: 5000 → 10000 → 20000 → … золота.'''
    upgrades = max(0, getattr(player, 'ring_upgrades', 0))
    return RING_UPGRADE_BASE_PRICE * (2 ** upgrades)


def can_add_item(stackable: bool, already_has: bool, cells_used: int,
                 capacity: int = INVENTORY_CAPACITY) -> bool:
    '''Можно ли добавить: стакается поверх существующего — да; иначе нужна свободная ячейка.'''
    if stackable and already_has:
        return True
    return cells_used < capacity


async def inventory_cells_used(session, player_id: int) -> int:
    return (await session.execute(
        select(func.count()).select_from(InventoryItem).where(InventoryItem.player_id == player_id)
    )).scalar_one()


async def add_item_to_inventory(session, player_id: int, item: Item,
                                capacity: int | None = None) -> bool:
    '''Добавить предмет с учётом стакаемости и лимита. True — добавил, False — полон.'''
    if item.stackable:
        inv = (await session.execute(
            select(InventoryItem).where(
                InventoryItem.player_id == player_id,
                InventoryItem.item_id == item.id,
            )
        )).scalars().first()
        if inv is not None:
            inv.quantity += 1
            return True
    if capacity is None:
        upgrades = (await session.execute(
            select(Player.ring_upgrades).where(Player.id == player_id)
        )).scalar_one_or_none() or 0
        capacity = ring_capacity_from_upgrades(upgrades)
    cells = await inventory_cells_used(session, player_id)
    if not can_add_item(item.stackable, False, cells, capacity):
        return False
    session.add(InventoryItem(player_id=player_id, item_id=item.id, quantity=1))
    return True


async def _grant_loot(session, player: Player, item_key: str | None) -> tuple[str, bool]:
    '''Выдать лут. Возвращает (название предмета, потерян ли из-за переполнения).'''
    if item_key is None:
        return '', False
    item = (await session.execute(select(Item).where(Item.key == item_key))).scalar_one_or_none()
    if item is None:
        return '', False
    added = await add_item_to_inventory(session, player.id, item)
    return (item.name, False) if added else ('', True)


async def remove_item_from_inventory(session, player_id: int, item_id: int, quantity: int = 1) -> bool:
    '''Убрать quantity предметов из инвентаря. False — предмета нет.'''
    inv = (await session.execute(
        select(InventoryItem).where(
            InventoryItem.player_id == player_id,
            InventoryItem.item_id == item_id,
        )
    )).scalars().first()
    if inv is None:
        return False
    if inv.quantity <= quantity:
        await session.delete(inv)
    else:
        inv.quantity -= quantity
    return True
