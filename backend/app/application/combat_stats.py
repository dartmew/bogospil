from sqlalchemy import select

from app.domain import combat as combat_rules
from app.domain.engine import PlayerStats
from app.domain.monster import Archetype as DomainArchetype
from app.application.cultivation import CULTIVATION_SLOT, equipped_cultivation_effects
from app.application.food import active_food_buff
from app.application.stances import stance_bonuses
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
    'crit_chance_bonus',
    'physical_damage_percent',
    'spell_damage_percent',
    'skill_damage_percent',
    'all_damage_percent',
    'damage_taken_percent',
    'armor_percent',
    'penetration_bonus',
    'escape_chance_bonus',
    'burn_turns_bonus',
    'cooldown_delta',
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
    '''Суммирует бонусы основной и второй руки, брони и украшений.'''
    weapon_damage = armor = penetration = 0.0
    luck_bonus = accuracy_bonus = concentration_bonus = 0
    for slot, item in eq_rows:
        if item is None:
            continue
        fx = item.effects or {}
        slot_name = getattr(slot, 'slot', slot)
        if slot_name == CULTIVATION_SLOT:
            # Бонусы техники культивации складываются в passives ниже, чтобы не удвоить их.
            continue
        if slot_name in ('weapon', 'main_hand', 'off_hand'):
            weapon_damage += fx.get('damage', 0)
            penetration += fx.get('penetration', 0)
        elif slot_name in ARMOR_SLOTS:
            armor += fx.get('armor', 0)
        luck_bonus += fx.get('luck_bonus', 0)
        accuracy_bonus += fx.get('accuracy_bonus', 0)
        concentration_bonus += fx.get('concentration_bonus', 0)
    return dict(weapon_damage=weapon_damage, armor=armor, penetration=penetration,
                luck_bonus=luck_bonus, accuracy_bonus=accuracy_bonus,
                concentration_bonus=concentration_bonus)


async def to_combat_stats(session, player: Player) -> PlayerStats:
    '''Полный боевой снимок: базовые статы + экипировка + пассивные навыки.'''
    eq_rows = (await session.execute(
        select(EquipmentSlot, Item)
        .outerjoin(Item, EquipmentSlot.item_id == Item.id)
        .where(EquipmentSlot.player_id == player.id)
    )).all()
    b = equipment_bonuses(eq_rows)
    stance = stance_bonuses(eq_rows, getattr(player, 'stance', None))
    cultivation_effects = next((
        item.effects or {} for slot, item in eq_rows
        if item is not None and getattr(slot, 'slot', slot) == CULTIVATION_SLOT
    ), {})

    passive_rows = (await session.execute(
        select(SkillSlot, Skill)
        .join(Skill, SkillSlot.skill_id == Skill.id)
        .where(SkillSlot.player_id == player.id, SkillSlot.slot_type == 'passive')
    )).all()
    p = passive_bonuses([skill.effects or {} for _, skill in passive_rows] + [cultivation_effects])
    armor = max(0.0, (b['armor'] + p['armor'] + stance['armor']) * (1 + p.get('armor_percent', 0) / 100))
    penetration = b['penetration'] + p.get('penetration_bonus', 0) + stance['penetration']
    food_buff = active_food_buff(player)
    food_bonus = food_buff.bonus if food_buff is not None else 0

    return PlayerStats(
        strength=player.strength + p['strength'] + (food_bonus if food_buff and food_buff.stat == 'strength' else 0),
        agility=player.agility + p['agility'] + stance['agility'] + (food_bonus if food_buff and food_buff.stat == 'agility' else 0),
        endurance=player.endurance + (food_bonus if food_buff and food_buff.stat == 'endurance' else 0),
        luck=player.luck + b['luck_bonus'] + p['luck'],
        accuracy=player.accuracy + b['accuracy_bonus'] + p['accuracy'] + stance['accuracy'],
        concentration=player.concentration + b['concentration_bonus'] + stance['concentration']
        + (food_bonus if food_buff and food_buff.stat == 'concentration' else 0),
        hp=player.hp,
        trauma_count=player.trauma_count,
        weapon_damage=b['weapon_damage'] + stance['weapon_damage'],
        armor=armor,
        penetration=penetration,
        hp_bonus_percent=p['hp_bonus_percent'],
        crit_damage_bonus=p['crit_damage_bonus'],
        passives=p,
    )


async def max_hp_for(session, player: Player) -> int:
    '''Максимальный HP с бонусами экипировки, пассивок и еды.'''
    stats = await to_combat_stats(session, player)
    return combat_rules.max_hp(stats.endurance, player.trauma_count, stats.hp_bonus_percent)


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
        cultivation_effects = await equipped_cultivation_effects(session, player.id)
        return passive_bonuses([effects or {} for (effects,) in rows] + [cultivation_effects])


async def passive_hp_bonus(session, player_id: int) -> float:
    rows = (await session.execute(
        select(SkillSlot, Skill)
        .join(Skill, SkillSlot.skill_id == Skill.id)
        .where(SkillSlot.player_id == player_id, SkillSlot.slot_type == 'passive')
    )).all()
    cultivation_effects = await equipped_cultivation_effects(session, player_id)
    return (
        sum((skill.effects or {}).get('hp_bonus_percent', 0) for _, skill in rows)
        + cultivation_effects.get('hp_bonus_percent', 0)
    )


def to_domain_archetype(a: ORMArchetype) -> DomainArchetype:
    return DomainArchetype(
        key=a.key, name=a.name,
        hp_mod=a.hp_mod, damage_mod=a.damage_mod,
        armor_mod=a.armor_mod, agility_mod=a.agility_mod,
        accuracy_mod=a.accuracy_mod,
    )
