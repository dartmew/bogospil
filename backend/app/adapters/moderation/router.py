import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, text

from app.adapters.moderation.auth import require_moderator
from app.application.combat_stats import to_combat_stats
from app.domain import combat
from app.infrastructure.db import async_session
from app.infrastructure.models import (
    Archetype, EquipmentSlot, InventoryItem, Item, Player, Skill, SkillSlot,
)
from app.infrastructure.redis import redis_client

router = APIRouter(dependencies=[Depends(require_moderator)])


def _player_row(p: Player) -> dict:
    return {
        'vk_id': p.vk_id,
        'current_floor': p.current_floor,
        'max_floor': p.max_floor,
        'hp': p.hp,
        'satiety': p.satiety,
        'gold': p.gold,
        'reputation': p.reputation,
        'trophies': p.trophies,
        'trauma_count': p.trauma_count,
    }


@router.get('/status')
async def status():
    '''Живость БД и Redis.'''
    db_ok = True
    try:
        async with async_session() as s:
            await s.execute(text('SELECT 1'))
    except Exception:
        db_ok = False
    redis_ok = True
    try:
        await redis_client.ping()
    except Exception:
        redis_ok = False
    return {'database': 'ok' if db_ok else 'error', 'redis': 'ok' if redis_ok else 'error'}


@router.get('/metrics')
async def metrics():
    '''Агрегаты: игроки, активные бои, валюты в обращении.'''
    async with async_session() as s:
        players = await s.scalar(select(func.count()).select_from(Player))
        gold = await s.scalar(select(func.coalesce(func.sum(Player.gold), 0)))
        reputation = await s.scalar(select(func.coalesce(func.sum(Player.reputation), 0)))
        trophies = await s.scalar(select(func.coalesce(func.sum(Player.trophies), 0)))
    active_battles = 0
    async for _ in redis_client.scan_iter(match='battle:*'):
        active_battles += 1
    return {
        'players': players,
        'active_battles': active_battles,
        'gold_in_circulation': gold,
        'reputation_in_circulation': reputation,
        'trophies_in_circulation': trophies,
    }


@router.get('/players')
async def list_players(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    search: int | None = None,
):
    '''Список игроков (поиск по vk_id).'''
    async with async_session() as s:
        q = select(Player).order_by(Player.id)
        if search is not None:
            q = q.where(Player.vk_id == search)
        players = (await s.execute(q.limit(limit).offset(offset))).scalars().all()
    return {'players': [_player_row(p) for p in players]}


@router.get('/players/{vk_id}')
async def player_detail(vk_id: int):
    '''Карточка игрока: профиль, боевые статы, инвентарь, экипировка, навыки.'''
    async with async_session() as s:
        player = (await s.execute(select(Player).where(Player.vk_id == vk_id))).scalar_one_or_none()
        if player is None:
            raise HTTPException(status_code=404, detail='Player not found')

        stats = await to_combat_stats(s, player)
        max_hp = combat.max_hp(player.endurance, player.trauma_count, stats.hp_bonus_percent)

        inv_rows = (await s.execute(
            select(InventoryItem, Item).join(Item, InventoryItem.item_id == Item.id)
            .where(InventoryItem.player_id == player.id)
        )).all()
        eq_rows = (await s.execute(
            select(EquipmentSlot, Item).outerjoin(Item, EquipmentSlot.item_id == Item.id)
            .where(EquipmentSlot.player_id == player.id)
        )).all()
        skill_rows = (await s.execute(
            select(SkillSlot, Skill).outerjoin(Skill, SkillSlot.skill_id == Skill.id)
            .where(SkillSlot.player_id == player.id)
        )).all()

    return {
        'player': _player_row(player),
        'profile': {
            'strength': player.strength,
            'agility': player.agility,
            'endurance': player.endurance,
            'luck': player.luck,
            'accuracy': player.accuracy,
            'concentration': player.concentration,
            'max_hp': max_hp,
        },
        'stats': {
            'weapon_damage': stats.weapon_damage,
            'armor': stats.armor,
            'penetration': stats.penetration,
            'hp_bonus_percent': stats.hp_bonus_percent,
        },
        'inventory': [
            {'item_id': inv.item_id, 'key': item.key, 'name': item.name, 'type': item.type, 'quantity': inv.quantity}
            for inv, item in inv_rows
        ],
        'equipment': [
            {'slot': slot.slot, 'item': {'key': item.key, 'name': item.name} if item else None}
            for slot, item in eq_rows
        ],
        'skills': [
            {'slot_type': slot.slot_type, 'slot_index': slot.slot_index, 'skill': skill.key if skill else None}
            for slot, skill in skill_rows
        ],
    }


@router.get('/battles')
async def battles():
    '''Активные бои (из Redis).'''
    result = []
    async for key in redis_client.scan_iter(match='battle:*'):
        vk_id = int(key.split(':', 1)[1])
        raw = await redis_client.get(key)
        result.append({'vk_id': vk_id, 'monster': json.loads(raw) if raw else None})
    return {'battles': result}


@router.get('/economy')
async def economy():
    '''Итоги экономики и топы игроков.'''
    async with async_session() as s:
        gold = await s.scalar(select(func.coalesce(func.sum(Player.gold), 0)))
        reputation = await s.scalar(select(func.coalesce(func.sum(Player.reputation), 0)))
        trophies = await s.scalar(select(func.coalesce(func.sum(Player.trophies), 0)))
        top_floor = (await s.execute(select(Player).order_by(Player.max_floor.desc()).limit(10))).scalars().all()
        top_rep = (await s.execute(select(Player).order_by(Player.reputation.desc()).limit(10))).scalars().all()
    return {
        'totals': {'gold': gold, 'reputation': reputation, 'trophies': trophies},
        'top_floor': [_player_row(p) for p in top_floor],
        'top_reputation': [_player_row(p) for p in top_rep],
    }


@router.get('/content')
async def content():
    '''Справочники: предметы, навыки, архетипы.'''
    async with async_session() as s:
        items = (await s.execute(select(Item).order_by(Item.id))).scalars().all()
        skills = (await s.execute(select(Skill).order_by(Skill.id))).scalars().all()
        archetypes = (await s.execute(select(Archetype).order_by(Archetype.id))).scalars().all()
    return {
        'items': [
            {'id': item.id, 'key': item.key, 'name': item.name, 'type': item.type, 'tier': item.tier, 'rarity': item.rarity}
            for item in items
        ],
        'skills': [
            {'id': skill.id, 'key': skill.key, 'name': skill.name, 'slot_type': skill.slot_type}
            for skill in skills
        ],
        'archetypes': [
            {'id': ar.id, 'key': ar.key, 'name': ar.name}
            for ar in archetypes
        ],
    }
