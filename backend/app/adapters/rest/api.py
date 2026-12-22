from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import select
from app.domain import combat
from app.infrastructure.db import async_session
from app.infrastructure.models import (
    EquipmentSlot, InventoryItem, Item, Player, Skill, SkillSlot,
)
from app.infrastructure.repositories import PlayerRepository
from app.adapters.rest.schemas import (
    EquipmentOut, EquipmentSetIn, InventoryItemOut, ItemOut, PlayerOut,
    SkillOut, SkillSlotOut,
)
from app.application.combat_stats import to_combat_stats
from app.application.alchemy import smelt_beast_cores
from app.application.economy import consume_item
from app.application.inventory import add_item_to_inventory, remove_item_from_inventory
from app.application.statuses import PotionStatus, SmeltStatus
from app.adapters.rest.auth import get_vk_user

DEFAULT_SKILL_SLOTS = [('active', 0), ('passive', 0), ('passive', 1)]

SLOT_TO_TYPE = {
    'weapon': 'weapon',
    'head': 'armor_head',
    'body': 'armor_body',
    'legs': 'armor_legs',
    'feet': 'armor_feet',
    'hands': 'armor_hands',
    'necklace': 'necklace',
    'ring1': 'ring',
    'ring2': 'ring',
}

SHOP_PRICES = {'potion_hp': 15}


RARITY_MULTIPLIER = {'common': 1, 'uncommon': 2, 'rare': 4, 'epic': 8, 'legendary': 16}

EQUIPMENT_SLOTS = ['weapon', 'head', 'body', 'legs', 'feet', 'hands', 'necklace', 'ring1', 'ring2']


def _sell_price(item: Item) -> int:
    return 10 * item.tier * RARITY_MULTIPLIER.get(item.rarity, 1)


router = APIRouter(prefix='/players', tags=['players'])


def _player_out(player: Player, attack: int = 0, armor: int = 0, penetration: int = 0,
                max_hp: int | None = None) -> PlayerOut:
    return PlayerOut(
        vk_id=player.vk_id,
        max_floor=player.max_floor,
        current_floor=player.current_floor,
        strength=player.strength,
        agility=player.agility,
        endurance=player.endurance,
        luck=player.luck,
        accuracy=player.accuracy,
        concentration=player.concentration,
        hp=player.hp,
        max_hp=max_hp if max_hp is not None else combat.max_hp(player.endurance, player.trauma_count),
        satiety=player.satiety,
        gold=player.gold,
        reputation=player.reputation,
        trophies=player.trophies,
        trauma_count=player.trauma_count,
        attack=attack,
        armor=armor,
        penetration=penetration,
    )


async def _get_player_or_404(session, vk_id: int) -> Player:
    '''Достать игрока или бросить 404.'''
    player = await PlayerRepository(session).get_by_vk_id(vk_id)
    if player is None:
        raise HTTPException(status_code=404, detail='Player not found')
    return player


@router.get('', response_model=PlayerOut)
async def get_player(vk_id: int = Depends(get_vk_user)):
    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)

        eq = await to_combat_stats(session, player)
        attack = player.strength * 2 + round(eq.weapon_damage)
        return _player_out(
            player,
            attack=attack,
            armor=round(eq.armor),
            penetration=round(eq.penetration),
            max_hp=combat.max_hp(player.endurance, player.trauma_count, eq.hp_bonus_percent),
        )


async def _ensure_skill_slots(session, player_id: int) -> None:
    existing = (await session.execute(
        select(SkillSlot).where(SkillSlot.player_id == player_id)
    )).scalars().all()
    if not existing:
        for slot_type, slot_index in DEFAULT_SKILL_SLOTS:
            session.add(SkillSlot(player_id=player_id, slot_type=slot_type, slot_index=slot_index))
        await session.commit()


@router.get('/inventory')
async def get_inventory(vk_id: int = Depends(get_vk_user)):
    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)

        await _ensure_equipment_slots(session, player.id)

        inv_rows = (await session.execute(
            select(InventoryItem, Item)
            .join(Item, InventoryItem.item_id == Item.id)
            .where(InventoryItem.player_id == player.id)
        )).all()

        eq_rows = (await session.execute(
            select(EquipmentSlot, Item)
            .outerjoin(Item, EquipmentSlot.item_id == Item.id)
            .where(EquipmentSlot.player_id == player.id)
        )).all()

        inventory = [
            InventoryItemOut(id=inv.id, quantity=inv.quantity, item=ItemOut.model_validate(item))
            for inv, item in inv_rows
        ]
        equipment = [
            EquipmentOut(slot=slot.slot, item=ItemOut.model_validate(item) if item else None)
            for slot, item in eq_rows
        ]
        return {'inventory': inventory, 'equipment': equipment}


@router.get('/skills')
async def get_skills(vk_id: int = Depends(get_vk_user)):
    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)

        await _ensure_skill_slots(session, player.id)

        rows = (await session.execute(
            select(SkillSlot, Skill)
            .outerjoin(Skill, SkillSlot.skill_id == Skill.id)
            .where(SkillSlot.player_id == player.id)
            .order_by(SkillSlot.slot_type, SkillSlot.slot_index)
        )).all()

        slots = [
            SkillSlotOut(
                slot_type=slot.slot_type,
                slot_index=slot.slot_index,
                skill=SkillOut.model_validate(skill) if skill else None,
            )
            for slot, skill in rows
        ]
        return {'slots': slots}


@router.post('/skills/{slot_type}/{slot_index}/insert/{item_id}')
async def insert_book(slot_type: str, slot_index: int, item_id: int, vk_id: int = Depends(get_vk_user)):
    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)

        book = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
        if book is None:
            raise HTTPException(status_code=404, detail='Book not found')
        skill_id = (book.effects or {}).get('skill_id')
        skill = (await session.execute(select(Skill).where(Skill.id == skill_id))).scalar_one_or_none()
        if skill is None or skill.slot_type != slot_type:
            raise HTTPException(status_code=400, detail='Skill type mismatch')

        await _ensure_skill_slots(session, player.id)
        slot = (await session.execute(
            select(SkillSlot).where(
                SkillSlot.player_id == player.id,
                SkillSlot.slot_type == slot_type,
                SkillSlot.slot_index == slot_index,
            )
        )).scalar_one_or_none()
        if slot is None:
            raise HTTPException(status_code=404, detail='Slot not found')

        slot.skill_id = skill_id
        if not await remove_item_from_inventory(session, player.id, item_id):
            raise HTTPException(status_code=404, detail='Book not in inventory')
        await session.commit()
        return {'status': 'ok'}


@router.post('/skills/{slot_type}/{slot_index}/remove')
async def remove_book(slot_type: str, slot_index: int, vk_id: int = Depends(get_vk_user)):
    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)

        await _ensure_skill_slots(session, player.id)
        slot = (await session.execute(
            select(SkillSlot).where(
                SkillSlot.player_id == player.id,
                SkillSlot.slot_type == slot_type,
                SkillSlot.slot_index == slot_index,
            )
        )).scalar_one_or_none()
        if slot is None or slot.skill_id is None:
            return {'status': 'ok'}

        skill = (await session.execute(select(Skill).where(Skill.id == slot.skill_id))).scalar_one()
        book = (await session.execute(
            select(Item).where(Item.key == f'book_{skill.key}')
        )).scalar_one_or_none()

        if book is not None:
            if not await add_item_to_inventory(session, player.id, book):
                raise HTTPException(status_code=400, detail='Inventory full')

        slot.skill_id = None
        await session.commit()
        return {'status': 'ok'}


@router.post('/equipment/{slot}')
async def set_equipment(slot: str, body: EquipmentSetIn, vk_id: int = Depends(get_vk_user)):
    if slot not in SLOT_TO_TYPE:
        raise HTTPException(status_code=400, detail='Unknown slot')

    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)

        eq = (await session.execute(
            select(EquipmentSlot).where(
                EquipmentSlot.player_id == player.id,
                EquipmentSlot.slot == slot,
            )
        )).scalar_one_or_none()
        if eq is None:
            eq = EquipmentSlot(player_id=player.id, slot=slot, item_id=None)
            session.add(eq)

        if body.item_id is None:
            # снять: вернуть предмет в инвентарь
            if eq.item_id is not None:
                old = (await session.execute(select(Item).where(Item.id == eq.item_id))).scalar_one_or_none()
                if old is not None and not await add_item_to_inventory(session, player.id, old):
                    raise HTTPException(status_code=400, detail='Inventory full')
                eq.item_id = None
            await session.commit()
            return {'status': 'ok'}

        # надеть
        item = (await session.execute(select(Item).where(Item.id == body.item_id))).scalar_one_or_none()
        if item is None:
            raise HTTPException(status_code=404, detail='Item not found')
        if item.type != SLOT_TO_TYPE[slot]:
            raise HTTPException(status_code=400, detail='Item type does not match slot')

        # 1) убрать новый предмет из инвентаря (освобождает ячейку)
        if not await remove_item_from_inventory(session, player.id, body.item_id):
            raise HTTPException(status_code=404, detail='Item not in inventory')
        await session.flush()

        # 2) вернуть старый предмет, если слот был занят
        if eq.item_id is not None:
            old = (await session.execute(select(Item).where(Item.id == eq.item_id))).scalar_one_or_none()
            if old is not None and not await add_item_to_inventory(session, player.id, old):
                raise HTTPException(status_code=400, detail='Inventory full')

        eq.item_id = body.item_id
        await session.commit()
        return {'status': 'ok'}


@router.post('/inventory/{item_id}/sell')
async def sell_item(item_id: int, vk_id: int = Depends(get_vk_user)):
    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)
        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
        if item is None:
            raise HTTPException(status_code=404, detail='Item not found')
        price = _sell_price(item)
        if not await remove_item_from_inventory(session, player.id, item_id):
            raise HTTPException(status_code=404, detail='Item not in inventory')
        player.gold += price
        await session.commit()
        return {'status': 'ok', 'price': price, 'gold': player.gold}


@router.post('/inventory/{item_id}/drop')
async def drop_item(item_id: int, vk_id: int = Depends(get_vk_user)):
    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)
        if not await remove_item_from_inventory(session, player.id, item_id):
            raise HTTPException(status_code=404, detail='Item not in inventory')
        await session.commit()
        return {'status': 'ok'}


@router.get('/skills/catalog')
async def list_skills_catalog():
    async with async_session() as session:
        skills = (await session.execute(select(Skill))).scalars().all()
        return {'skills': [SkillOut.model_validate(s) for s in skills]}


async def _ensure_equipment_slots(session, player_id: int) -> None:
    existing = (await session.execute(
        select(EquipmentSlot.slot).where(EquipmentSlot.player_id == player_id)
    )).scalars().all()
    for slot in EQUIPMENT_SLOTS:
        if slot not in existing:
            session.add(EquipmentSlot(player_id=player_id, slot=slot, item_id=None))
    await session.commit()


@router.post('/inventory/{item_id}/use')
async def use_item(item_id: int, stat: str | None = None, vk_id: int = Depends(get_vk_user)):
    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)
        r = await consume_item(session, player, item_id, stat=stat)
        if r.status == PotionStatus.NO_ITEM:
            raise HTTPException(status_code=404, detail='Item not in inventory')
        if r.status == PotionStatus.NEED_STAT_CHOICE:
            raise HTTPException(status_code=400, detail='Choose a stat: strength, agility, endurance, luck, accuracy')
        if r.status == PotionStatus.INVALID_STAT:
            raise HTTPException(status_code=400, detail='Unknown stat')
        return {
            'status': 'ok', 'hp': player.hp, 'max_hp': r.max_hp,
            'stat': r.stat, 'stat_value': r.stat_value,
        }


@router.post('/alchemy/smelt-core')
async def smelt_core(vk_id: int = Depends(get_vk_user)):
    '''Алхимическая печь: 50 Ядер зверя → шанс 30% получить Небесное ядро.'''
    r = await smelt_beast_cores(vk_id)
    if r.status == SmeltStatus.NOT_ENOUGH_CORES:
        raise HTTPException(status_code=400, detail='Need 50 beast cores')
    if r.status == SmeltStatus.INVENTORY_FULL:
        raise HTTPException(status_code=400, detail='Inventory full')
    if r.status == SmeltStatus.NO_RECIPE:
        raise HTTPException(status_code=500, detail='Recipe unavailable')
    return {
        'status': 'ok', 'success': r.success, 'consumed': r.consumed, 'returned': r.returned,
        'gained': r.gained, 'remaining_cores': r.remaining_cores,
    }


@router.get('/shop/catalog')
async def shop_catalog():
    async with async_session() as session:
        items = (await session.execute(
            select(Item).where(Item.key.in_(SHOP_PRICES.keys()))
        )).scalars().all()
        return {'items': [
            {'item': ItemOut.model_validate(i), 'price': SHOP_PRICES[i.key]}
            for i in items
        ]}


@router.post('/shop/buy/{item_id}')
async def buy_shop_item(item_id: int, vk_id: int = Depends(get_vk_user)):
    async with async_session() as session:
        player = await _get_player_or_404(session, vk_id)

        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
        if item is None or item.key not in SHOP_PRICES:
            raise HTTPException(status_code=404, detail='Item not in shop')

        price = SHOP_PRICES[item.key]
        if player.gold < price:
            raise HTTPException(status_code=400, detail='Not enough gold')

        player.gold -= price

        if not await add_item_to_inventory(session, player.id, item):
            raise HTTPException(status_code=400, detail='Inventory full')
        await session.commit()
        return {'status': 'ok', 'gold': player.gold}
