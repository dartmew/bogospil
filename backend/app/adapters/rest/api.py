from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.adapters.rest.schemas import (
    EquipmentOut, InventoryItemOut, ItemOut, PlayerOut, SkillOut, SkillSlotOut,
)
from app.domain import combat
from app.infrastructure.db import async_session
from app.infrastructure.models import (
    EquipmentSlot, InventoryItem, Item, Player, Skill, SkillSlot,
)
from app.infrastructure.repositories import PlayerRepository
from app.adapters.rest.schemas import (
    EquipmentOut, EquipmentSetIn, InventoryItemOut, ItemOut, PlayerOut,
    SkillOut, SkillSetIn, SkillSlotOut,
)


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


def _player_out(player: Player, attack: int = 0, armor: int = 0, penetration: int = 0) -> PlayerOut:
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
        max_hp=combat.max_hp(player.endurance, player.trauma_count),
        satiety=player.satiety,
        gold=player.gold,
        reputation=player.reputation,
        trophies=player.trophies,
        trauma_count=player.trauma_count,
        attack=attack,
        armor=armor,
        penetration=penetration,
    )


@router.get('/{vk_id}', response_model=PlayerOut)
async def get_player(vk_id: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

        eq_rows = (await session.execute(
            select(EquipmentSlot, Item)
            .outerjoin(Item, EquipmentSlot.item_id == Item.id)
            .where(EquipmentSlot.player_id == player.id)
        )).all()

        weapon_damage = 0
        penetration = 0
        armor = 0
        for slot, item in eq_rows:
            if item is None:
                continue
            effects = item.effects or {}
            if slot.slot == 'weapon':
                weapon_damage += effects.get('damage', 0)
                penetration += effects.get('penetration', 0)
            elif slot.slot in ('head', 'body', 'legs', 'feet', 'hands'):
                armor += effects.get('armor', 0)

        attack = player.strength * 2 + weapon_damage
        return _player_out(player, attack=attack, armor=armor, penetration=penetration)


async def _ensure_skill_slots(session, player_id: int) -> None:
    existing = (await session.execute(
        select(SkillSlot).where(SkillSlot.player_id == player_id)
    )).scalars().all()
    if not existing:
        for slot_type, slot_index in DEFAULT_SKILL_SLOTS:
            session.add(SkillSlot(player_id=player_id, slot_type=slot_type, slot_index=slot_index))
        await session.commit()


async def _add_to_inventory(session, player_id: int, item_id: int) -> None:
    item = (await session.execute(
        select(Item).where(Item.id == item_id)
    )).scalar_one_or_none()
    if item is None:
        return

    if item.stackable:
        inv = (await session.execute(
            select(InventoryItem).where(
                InventoryItem.player_id == player_id,
                InventoryItem.item_id == item_id,
            )
        )).scalars().first()
        if inv is None:
            session.add(InventoryItem(player_id=player_id, item_id=item_id, quantity=1))
        else:
            inv.quantity += 1
    else:
        session.add(InventoryItem(player_id=player_id, item_id=item_id, quantity=1))


@router.get('/{vk_id}', response_model=PlayerOut)
async def get_player(vk_id: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')
        return _player_out(player)


@router.get('/{vk_id}/inventory')
async def get_inventory(vk_id: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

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


@router.get('/{vk_id}/skills')
async def get_skills(vk_id: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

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


@router.post('/{vk_id}/skills/{slot_type}/{slot_index}/insert/{item_id}')
async def insert_book(vk_id: int, slot_type: str, slot_index: int, item_id: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

        inv = (await session.execute(
            select(InventoryItem).where(
                InventoryItem.player_id == player.id,
                InventoryItem.item_id == item_id,
            )
        )).scalars().first()
        if inv is None:
            raise HTTPException(status_code=404, detail='Book not in inventory')

        book = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one()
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
        if inv.quantity <= 1:
            await session.delete(inv)
        else:
            inv.quantity -= 1
        await session.commit()
        return {'status': 'ok'}


@router.post('/{vk_id}/skills/{slot_type}/{slot_index}/remove')
async def remove_book(vk_id: int, slot_type: str, slot_index: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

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
            existing = (await session.execute(
                select(InventoryItem).where(
                    InventoryItem.player_id == player.id,
                    InventoryItem.item_id == book.id,
                )
            )).scalars().first()
            if existing is None:
                session.add(InventoryItem(player_id=player.id, item_id=book.id, quantity=1))
            else:
                existing.quantity += 1

        slot.skill_id = None
        await session.commit()
        return {'status': 'ok'}


@router.post('/{vk_id}/equipment/{slot}')
async def set_equipment(vk_id: int, slot: str, body: EquipmentSetIn):
    if slot not in SLOT_TO_TYPE:
        raise HTTPException(status_code=400, detail='Unknown slot')

    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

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
            if eq.item_id is not None:
                await _add_to_inventory(session, player.id, eq.item_id)
                eq.item_id = None
        else:
            item = (await session.execute(
                select(Item).where(Item.id == body.item_id)
            )).scalar_one_or_none()
            if item is None:
                raise HTTPException(status_code=404, detail='Item not found')
            if item.type != SLOT_TO_TYPE[slot]:
                raise HTTPException(status_code=400, detail='Item type does not match slot')

            inv = (await session.execute(
                select(InventoryItem).where(
                    InventoryItem.player_id == player.id,
                    InventoryItem.item_id == body.item_id,
                )
            )).scalars().first()
            if inv is None:
                raise HTTPException(status_code=404, detail='Item not in inventory')

            if eq.item_id is not None:
                await _add_to_inventory(session, player.id, eq.item_id)
            if inv.quantity <= 1:
                await session.delete(inv)
            else:
                inv.quantity -= 1
            eq.item_id = body.item_id

        await session.commit()
        return {'status': 'ok'}


@router.post('/{vk_id}/inventory/{item_id}/sell')
async def sell_item(vk_id: int, item_id: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

        inv = (await session.execute(
            select(InventoryItem).where(
                InventoryItem.player_id == player.id,
                InventoryItem.item_id == item_id,
            )
        )).scalars().first()
        if inv is None:
            raise HTTPException(status_code=404, detail='Item not in inventory')

        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one()
        price = _sell_price(item)

        if inv.quantity <= 1:
            await session.delete(inv)
        else:
            inv.quantity -= 1
        player.gold += price
        await session.commit()
        return {'status': 'ok', 'price': price, 'gold': player.gold}


@router.post('/{vk_id}/inventory/{item_id}/drop')
async def drop_item(vk_id: int, item_id: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

        inv = (await session.execute(
            select(InventoryItem).where(
                InventoryItem.player_id == player.id,
                InventoryItem.item_id == item_id,
            )
        )).scalars().first()
        if inv is None:
            raise HTTPException(status_code=404, detail='Item not in inventory')

        if inv.quantity <= 1:
            await session.delete(inv)
        else:
            inv.quantity -= 1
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


@router.post('/{vk_id}/inventory/{item_id}/use')
async def use_item(vk_id: int, item_id: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

        inv = (await session.execute(
            select(InventoryItem).where(
                InventoryItem.player_id == player.id,
                InventoryItem.item_id == item_id,
            )
        )).scalars().first()
        if inv is None:
            raise HTTPException(status_code=404, detail='Item not in inventory')

        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one()
        if item.type != 'consumable':
            raise HTTPException(status_code=400, detail='Not a consumable')

        effects = item.effects or {}
        max_hp = combat.max_hp(player.endurance, player.trauma_count)

        if 'heal_percent' in effects:
            heal = round(max_hp * effects['heal_percent'] / 100)
            player.hp = min(player.hp + heal, max_hp)

        if inv.quantity <= 1:
            await session.delete(inv)
        else:
            inv.quantity -= 1

        await session.commit()
        return {'status': 'ok', 'hp': player.hp, 'max_hp': max_hp}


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


@router.post('/{vk_id}/shop/buy/{item_id}')
async def buy_shop_item(vk_id: int, item_id: int):
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
        if item is None or item.key not in SHOP_PRICES:
            raise HTTPException(status_code=404, detail='Item not in shop')

        price = SHOP_PRICES[item.key]
        if player.gold < price:
            raise HTTPException(status_code=400, detail='Not enough gold')

        player.gold -= price

        inv = (await session.execute(
            select(InventoryItem).where(
                InventoryItem.player_id == player.id,
                InventoryItem.item_id == item.id,
            )
        )).scalars().first()
        if inv is None:
            session.add(InventoryItem(player_id=player.id, item_id=item.id, quantity=1))
        else:
            inv.quantity += 1

        await session.commit()
        return {'status': 'ok', 'gold': player.gold}