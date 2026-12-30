from typing import NamedTuple

from sqlalchemy import select

from app.application.inventory import add_item_to_inventory, remove_item_from_inventory
from app.application.cultivation import CULTIVATION_LEVEL_REQUIRED, CULTIVATION_PRICES
from app.application.players import _get_or_create_player
from app.application.statuses import PavilionStatus
from app.infrastructure.db import async_session
from app.infrastructure.events import publish_event
from app.infrastructure.models import InventoryItem, Item, Player


class TechniqueCategory(NamedTuple):
    title: str
    description: str
    keys: tuple[str, ...]


PavilionCategory = TechniqueCategory

TECHNIQUE_CATEGORIES = {
    'general': PavilionCategory(
        'Общие техники',
        'Основы, полезные любому культиватору.',
        ('power_strike', 'crosswind', 'toughness', 'purse_guard', 'bully', 'quiet_rest'),
    ),
    'mage': PavilionCategory(
        'Путь пламени',
        'Заклинания растут от Концентрации, а горение усиливает связки.',
        ('fireball', 'ash_burst', 'flame_fan', 'living_fire', 'smoke_trail'),
    ),
    'rogue': PavilionCategory(
        'Путь тени',
        'Урон от Ловкости, критические удары и ответ после уклонения.',
        ('quick_stab', 'shadow_cut', 'weak_spot', 'shadow_reply'),
    ),
    'tank': PavilionCategory(
        'Путь земли',
        'Урон от здоровья и брони, отражение удара и стойкость.',
        ('earth_weight', 'earth_cover', 'retaliation', 'stone_stamina'),
    ),
}

# (золото, Ядра зверя) — обе цены обязательны.
TECHNIQUE_CATEGORY_PRICES: dict[str, tuple[int, int]] = {
    'general': (5000, 100),
    'mage': (10000, 200),
    'rogue': (10000, 200),
    'tank': (10000, 200),
}

TECHNIQUE_CATEGORY = {
    key: category_key
    for category_key, category in TECHNIQUE_CATEGORIES.items()
    for key in category.keys
}
TECHNIQUE_PRICES = {
    key: TECHNIQUE_CATEGORY_PRICES[category_key]
    for key, category_key in TECHNIQUE_CATEGORY.items()
}


class PavilionOffer(NamedTuple):
    item_id: int
    key: str
    name: str
    description: str
    gold_price: int
    core_price: int
    owned: int
    category: str


class PavilionView(NamedTuple):
    offers: list[PavilionOffer]
    gold: int
    cores: int


class PavilionBuyResult(NamedTuple):
    status: PavilionStatus
    player: Player
    item_name: str = ''
    gold_price: int = 0
    core_price: int = 0
    remaining_cores: int = 0


class CultivationOffer(NamedTuple):
    item_id: int
    key: str
    name: str
    description: str
    gold_price: int
    core_price: int
    reputation_price: int
    required_level: int
    owned: int
    locked: bool


class CultivationView(NamedTuple):
    offers: list[CultivationOffer]
    gold: int
    cores: int
    reputation: int
    level: int


class CultivationBuyResult(NamedTuple):
    status: PavilionStatus
    player: Player
    item_name: str = ''
    gold_price: int = 0
    core_price: int = 0
    reputation_price: int = 0
    required_level: int = 0
    remaining_cores: int = 0


async def _core_stock(session, player_id: int) -> tuple[Item | None, InventoryItem | None]:
    core = (await session.execute(select(Item).where(Item.key == 'beast_core'))).scalar_one_or_none()
    if core is None:
        return None, None
    inv = (await session.execute(
        select(InventoryItem).where(
            InventoryItem.player_id == player_id,
            InventoryItem.item_id == core.id,
        )
    )).scalars().first()
    return core, inv


async def get_pavilion_view(vk_id: int, category: str | None = None) -> PavilionView:
    '''Витрина Павильона: книги с ценами в золоте и ядрах, количество уже имеющихся.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        keys = list(TECHNIQUE_CATEGORY)
        if category is not None:
            keys = list(TECHNIQUE_CATEGORIES[category].keys)
        items = (await session.execute(
            select(Item).where(Item.key.in_([f'book_{key}' for key in keys]))
        )).scalars().all()
        by_key = {item.key.removeprefix('book_'): item for item in items}
        owned_rows = (await session.execute(
            select(InventoryItem.item_id, InventoryItem.quantity).where(
                InventoryItem.player_id == player.id,
                InventoryItem.item_id.in_([item.id for item in items]),
            )
        )).all()
        owned = {item_id: quantity for item_id, quantity in owned_rows}
        _, core_inv = await _core_stock(session, player.id)
        offers = []
        for key in keys:
            item = by_key.get(key)
            if item is None:
                continue
            gold_price, core_price = TECHNIQUE_PRICES[key]
            offers.append(PavilionOffer(
                item_id=item.id,
                key=key,
                name=item.name,
                description=item.description or '',
                gold_price=gold_price,
                core_price=core_price,
                owned=owned.get(item.id, 0),
                category=TECHNIQUE_CATEGORY[key],
            ))
        return PavilionView(offers=offers, gold=player.gold, cores=core_inv.quantity if core_inv else 0)


async def buy_technique(vk_id: int, item_id: int) -> PavilionBuyResult:
    '''Купить книгу техники: списать золото и Ядра зверя одновременно.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
        if item is None or not item.key.startswith('book_'):
            return PavilionBuyResult(PavilionStatus.NOT_FOUND, player)
        skill_key = item.key.removeprefix('book_')
        if skill_key not in TECHNIQUE_PRICES:
            return PavilionBuyResult(PavilionStatus.NOT_FOUND, player)
        gold_price, core_price = TECHNIQUE_PRICES[skill_key]
        if player.gold < gold_price:
            return PavilionBuyResult(
                PavilionStatus.NOT_ENOUGH_GOLD, player, item.name, gold_price, core_price,
            )

        core, core_inv = await _core_stock(session, player.id)
        remaining_cores = core_inv.quantity if core_inv else 0
        if core_inv is None or core_inv.quantity < core_price:
            return PavilionBuyResult(
                PavilionStatus.NOT_ENOUGH_CORES, player, item.name, gold_price, core_price, remaining_cores,
            )

        if not await add_item_to_inventory(session, player.id, item):
            return PavilionBuyResult(
                PavilionStatus.INVENTORY_FULL, player, item.name, gold_price, core_price, remaining_cores,
            )

        player.gold -= gold_price
        assert core is not None
        await remove_item_from_inventory(session, player.id, core.id, core_price)
        await session.commit()
        remaining_cores -= core_price
        await publish_event('buy_technique', vk_id, {
            'technique': skill_key, 'gold_price': gold_price, 'core_price': core_price,
        })
        return PavilionBuyResult(
            PavilionStatus.OK, player, item.name, gold_price, core_price, remaining_cores,
        )


async def get_cultivation_view(vk_id: int) -> CultivationView:
    '''Отдельная витрина техник культивации: золото, Ядра и репутация.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        items = (await session.execute(
            select(Item).where(Item.key.in_(CULTIVATION_PRICES))
        )).scalars().all()
        by_key = {item.key: item for item in items}
        owned_rows = (await session.execute(
            select(InventoryItem.item_id, InventoryItem.quantity).where(
                InventoryItem.player_id == player.id,
                InventoryItem.item_id.in_([item.id for item in items]),
            )
        )).all()
        owned = {item_id: quantity for item_id, quantity in owned_rows}
        _, core_inv = await _core_stock(session, player.id)
        offers = []
        for key, (gold_price, core_price, reputation_price) in CULTIVATION_PRICES.items():
            item = by_key.get(key)
            if item is None:
                continue
            offers.append(CultivationOffer(
                item_id=item.id,
                key=key,
                name=item.name,
                description=item.description or '',
                gold_price=gold_price,
                core_price=core_price,
                reputation_price=reputation_price,
                required_level=CULTIVATION_LEVEL_REQUIRED,
                owned=owned.get(item.id, 0),
                locked=player.max_floor < CULTIVATION_LEVEL_REQUIRED,
            ))
        return CultivationView(
            offers, player.gold, core_inv.quantity if core_inv else 0,
            player.reputation, player.max_floor,
        )


async def buy_cultivation_technique(vk_id: int, item_id: int) -> CultivationBuyResult:
    '''Купить технику культивации: нужны 10-я ступень, золото, Ядра и репутация.'''
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
        if item is None or item.key not in CULTIVATION_PRICES:
            return CultivationBuyResult(PavilionStatus.NOT_FOUND, player)
        gold_price, core_price, reputation_price = CULTIVATION_PRICES[item.key]
        if player.max_floor < CULTIVATION_LEVEL_REQUIRED:
            return CultivationBuyResult(
                PavilionStatus.LEVEL_TOO_LOW, player, item.name,
                gold_price, core_price, reputation_price, CULTIVATION_LEVEL_REQUIRED,
            )
        if player.gold < gold_price:
            return CultivationBuyResult(
                PavilionStatus.NOT_ENOUGH_GOLD, player, item.name,
                gold_price, core_price, reputation_price,
            )
        core, core_inv = await _core_stock(session, player.id)
        remaining_cores = core_inv.quantity if core_inv else 0
        if core_inv is None or core_inv.quantity < core_price:
            return CultivationBuyResult(
                PavilionStatus.NOT_ENOUGH_CORES, player, item.name,
                gold_price, core_price, reputation_price, remaining_cores=remaining_cores,
            )
        if player.reputation < reputation_price:
            return CultivationBuyResult(
                PavilionStatus.NOT_ENOUGH_REPUTATION, player, item.name,
                gold_price, core_price, reputation_price,
            )
        if not await add_item_to_inventory(session, player.id, item):
            return CultivationBuyResult(
                PavilionStatus.INVENTORY_FULL, player, item.name,
                gold_price, core_price, reputation_price,
                remaining_cores=remaining_cores,
            )
        player.gold -= gold_price
        player.reputation -= reputation_price
        assert core is not None
        await remove_item_from_inventory(session, player.id, core.id, core_price)
        await session.commit()
        remaining_cores -= core_price
        await publish_event('buy_cultivation_technique', vk_id, {
            'technique': item.key, 'gold_price': gold_price, 'core_price': core_price,
            'reputation_price': reputation_price,
        })
        return CultivationBuyResult(
            PavilionStatus.OK, player, item.name, gold_price, core_price,
            reputation_price, remaining_cores=remaining_cores,
        )
