from sqlalchemy import select

from app.domain.engine import PlayerStats
from app.domain.monster import Archetype as DomainArchetype
from app.infrastructure.db import async_session
from app.infrastructure.models import (
    Archetype as ORMArchetype, EquipmentSlot, Item, Player, Skill, SkillSlot,
)


ARMOR_SLOTS = ('head', 'body', 'legs', 'feet', 'hands')
JEWELRY_SLOTS = ('necklace', 'ring1', 'ring2')

PASSIVE_STAT_KEYS = {
    'strength_bonus': 'strength',
    'agility_bonus': 'agility',
    'luck_bonus': 'luck',
    'accuracy_bonus': 'accuracy',
    'armor_bonus': 'armor',
    'hp_bonus_percent': 'hp_bonus_percent',
}

PASSIVE_EXTRA_KEYS = (
    'crit_damage_bonus',
    'burn_spell_bonus_percent',
    'burn_damage_reduction_percent',
    'dodge_counter_percent',
    'retaliation_percent',
    'low_hp_damage_reduction_percent',
    'encounter_bonus_percent',
    'purse_guard',
    'quiet_rest',
)


def passive_bonuses(skill_effects: list[dict]) -> dict:
    '''Суммирует бонусы пассивных навыков по списку их effects.'''
    out = {'strength': 0, 'agility': 0, 'luck': 0, 'accuracy': 0, 'armor': 0, 'hp_bonus_percent': 0.0}
    out.update({key: 0.0 for key in PASSIVE_EXTRA_KEYS})
    for fx in skill_effects:
        fx = fx or {}
        for key, target in PASSIVE_STAT_KEYS.items():
            if key in fx:
                out[target] += fx[key]
        for key in PASSIVE_EXTRA_KEYS:
            if key in fx:
                out[key] += fx[key]
    return out


def equipment_bonuses(eq_rows) -> dict:
    '''Суммирует боевые бонусы экипировки: урон/броня/пробивание + вторичные статы украшений.'''
    weapon_damage = armor = penetration = 0.0
    luck_bonus = accuracy_bonus = 0
    for slot, item in eq_rows:
        if item is None:
            continue
        fx = item.effects or {}
        if slot.slot == 'weapon':
            weapon_damage += fx.get('damage', 0)
            penetration += fx.get('penetration', 0)
        elif slot.slot in ARMOR_SLOTS:
            armor += fx.get('armor', 0)
        elif slot.slot in JEWELRY_SLOTS:
            luck_bonus += fx.get('luck_bonus', 0)
            accuracy_bonus += fx.get('accuracy_bonus', 0)
    return dict(weapon_damage=weapon_damage, armor=armor, penetration=penetration,
                luck_bonus=luck_bonus, accuracy_bonus=accuracy_bonus)


async def to_combat_stats(session, player: Player) -> PlayerStats:
    '''Полный боевой снимок: базовые статы + экипировка + пассивные навыки.'''
    eq_rows = (await session.execute(
        select(EquipmentSlot, Item)
        .outerjoin(Item, EquipmentSlot.item_id == Item.id)
        .where(EquipmentSlot.player_id == player.id)
    )).all()
    b = equipment_bonuses(eq_rows)

    passive_rows = (await session.execute(
        select(SkillSlot, Skill)
        .join(Skill, SkillSlot.skill_id == Skill.id)
        .where(SkillSlot.player_id == player.id, SkillSlot.slot_type == 'passive')
    )).all()
    p = passive_bonuses([skill.effects or {} for _, skill in passive_rows])

    return PlayerStats(
        strength=player.strength + p['strength'],
        agility=player.agility + p['agility'],
        endurance=player.endurance,
        luck=player.luck + b['luck_bonus'] + p['luck'],
        accuracy=player.accuracy + b['accuracy_bonus'] + p['accuracy'],
        concentration=player.concentration,
        hp=player.hp,
        trauma_count=player.trauma_count,
        weapon_damage=b['weapon_damage'],
        armor=b['armor'] + p['armor'],
        penetration=b['penetration'],
        hp_bonus_percent=p['hp_bonus_percent'],
        crit_damage_bonus=p['crit_damage_bonus'],
        passives=p,
    )


async def get_player_passive_bonuses(vk_id: int) -> dict:
    '''Активные пассивные эффекты игрока (для событий и исследования).'''
    async with async_session() as session:
        player = (await session.execute(select(Player).where(Player.vk_id == vk_id))).scalar_one_or_none()
        if player is None:
            return passive_bonuses([])
        rows = (await session.execute(
            select(Skill.effects)
            .join(SkillSlot, SkillSlot.skill_id == Skill.id)
            .where(SkillSlot.player_id == player.id, SkillSlot.slot_type == 'passive')
        )).all()
        return passive_bonuses([effects or {} for (effects,) in rows])


async def passive_hp_bonus(session, player_id: int) -> float:
    rows = (await session.execute(
        select(SkillSlot, Skill)
        .join(Skill, SkillSlot.skill_id == Skill.id)
        .where(SkillSlot.player_id == player_id, SkillSlot.slot_type == 'passive')
    )).all()
    return sum((skill.effects or {}).get('hp_bonus_percent', 0) for _, skill in rows)


def to_domain_archetype(a: ORMArchetype) -> DomainArchetype:
    return DomainArchetype(
        key=a.key, name=a.name,
        hp_mod=a.hp_mod, damage_mod=a.damage_mod,
        armor_mod=a.armor_mod, agility_mod=a.agility_mod,
        accuracy_mod=a.accuracy_mod,
    )
