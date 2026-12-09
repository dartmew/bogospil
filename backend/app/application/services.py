import json
from dataclasses import dataclass

from sqlalchemy import func, select
import random

from app.application import game
from app.application.statuses import (
    ActionStatus, BuyStatus, EatStatus, PotionStatus, RestStatus, TraumaStatus,
)
from app.domain import combat
from app.domain.engine import AttackResult, Combatant, PlayerStats
from app.domain.events import ALL_EVENTS, EventResult
from app.domain.monster import Archetype as DomainArchetype
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.db import async_session
from app.infrastructure.models import (
    Archetype as ORMArchetype, Player, Item, EquipmentSlot, InventoryItem, Skill, SkillSlot,
)
from app.infrastructure.repositories import PlayerRepository
from app.infrastructure.death_repository import DeathRepository
from app.infrastructure.event_repository import EventRepository
from app.infrastructure.action_repository import ActionRepository
from app.infrastructure.trauma_repository import TraumaRepository
from app.infrastructure.guardian_repository import GuardianRepository
from app.infrastructure.redis import redis_client

EVENTS_BY_KEY = {cls.key: cls for cls in ALL_EVENTS}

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


def passive_bonuses(skill_effects: list[dict]) -> dict:
    '''Суммирует бонусы пассивных навыков по списку их effects.'''
    out = {'strength': 0, 'agility': 0, 'luck': 0, 'accuracy': 0, 'armor': 0, 'hp_bonus_percent': 0.0}
    for fx in skill_effects:
        fx = fx or {}
        for key, target in PASSIVE_STAT_KEYS.items():
            if key in fx:
                out[target] += fx[key]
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


@dataclass
class BattleTurn:
    '''Исход одного хода в бою.'''
    player: Player
    monster: Combatant | None
    player_hit: AttackResult
    monster_hit: AttackResult | None
    victory: bool = False
    defeat: bool = False
    fled: bool = False
    trophies: int = 0
    reputation: int = 0
    lost_stat: str | None = None
    on_cooldown: bool = False
    cooldown_remaining: int = 0
    skill_name: str = ''
    loot_name: str = ''
    loot_lost: bool = False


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
    )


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


STARTING_KIT = [
    ('potion_hp', 2),
    ('sword_t1', 1),
    ('book_power_strike', 1),
]


async def _grant_starting_kit(session, player: Player) -> None:
    '''Стартовый набор при первом входе.'''
    for key, quantity in STARTING_KIT:
        item = (await session.execute(select(Item).where(Item.key == key))).scalar_one_or_none()
        if item is None:
            continue
        for _ in range(quantity):
            await add_item_to_inventory(session, player.id, item)
    await session.commit()


async def get_or_create_player(vk_id: int) -> Player:
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
            await _grant_starting_kit(session, player)
        return player


async def get_player(vk_id: int) -> Player | None:
    async with async_session() as session:
        repo = PlayerRepository(session)
        return await repo.get_by_vk_id(vk_id)


async def try_start_action(vk_id: int, satiety_cost: int = 0) -> tuple[ActionStatus | None, Player, int]:
    '''Атомарная попытка начать действие. Возвращает (причина | None, player, delay).'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        if await EventRepository().is_pending(vk_id):
            return ActionStatus.EVENT, player, 0
        delay = game.action_delay(player.satiety)
        if not await ActionRepository().try_claim(vk_id, delay):
            return ActionStatus.ACTION, player, 0
        if satiety_cost:
            player.satiety = max(0, player.satiety - satiety_cost)
            await repo.save(player)
    return None, player, delay


async def is_busy(vk_id: int) -> bool:
    return await ActionRepository().is_busy(vk_id)


async def set_event_pending(vk_id: int) -> None:
    await EventRepository().set_pending(vk_id)


async def clear_event_pending(vk_id: int) -> None:
    await EventRepository().clear(vk_id)


async def is_battling(vk_id: int) -> bool:
    return await BattleRepository().get(vk_id) is not None


async def get_battle(vk_id: int) -> tuple[Player, Combatant] | None:
    '''Возвращает (player, monster) для активного боя, или None.'''
    monster = await BattleRepository().get(vk_id)
    if monster is None:
        return None
    return await get_or_create_player(vk_id), monster


async def move_up(vk_id: int) -> tuple[bool, Player]:
    '''Выше — подъём.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        moved = player.current_floor < player.max_floor
        if moved:
            player.current_floor += 1
            await repo.save(player)
            await GuardianRepository().reset(vk_id)
        return moved, player


async def move_down(vk_id: int) -> tuple[bool, Player]:
    '''Ниже — спуск.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        moved = player.current_floor > 1
        if moved:
            player.current_floor -= 1
            await repo.save(player)
        return moved, player


async def _generate_monster(vk_id: int) -> tuple[Player, Combatant]:
    player = await get_or_create_player(vk_id)
    guardian_repo = GuardianRepository()
    pity = await guardian_repo.get(vk_id)
    frontier = player.current_floor >= player.max_floor

    if game.should_spawn_guardian(pity, frontier):
        monster = game.start_guardian_battle(player.current_floor)
        await guardian_repo.reset(vk_id)
    else:
        async with async_session() as session:
            orm_archetypes = list((await session.execute(select(ORMArchetype))).scalars().all())
            monster = game.start_battle(player.current_floor, [to_domain_archetype(a) for a in orm_archetypes])
        if frontier:
            await guardian_repo.increment(vk_id)
    return player, monster


async def _grant_loot(session, player: Player, item_key: str | None) -> tuple[str, bool]:
    '''Выдать лут. Возвращает (название предмета, потерян ли из-за переполнения).'''
    if item_key is None:
        return '', False
    item = (await session.execute(select(Item).where(Item.key == item_key))).scalar_one_or_none()
    if item is None:
        return '', False
    added = await add_item_to_inventory(session, player.id, item)
    return (item.name, False) if added else ('', True)


INVENTORY_CAPACITY = 10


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


async def add_item_to_inventory(session, player_id: int, item: Item) -> bool:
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
    cells = await inventory_cells_used(session, player_id)
    if not can_add_item(item.stackable, False, cells):
        return False
    session.add(InventoryItem(player_id=player_id, item_id=item.id, quantity=1))
    return True


async def start_battle_from_event(vk_id: int) -> tuple[Player, Combatant]:
    '''Сражаться: начать бой.'''
    player, monster = await _generate_monster(vk_id)
    await BattleRepository().save(vk_id, monster)
    return player, monster


async def try_sneak(vk_id: int) -> tuple[bool, Player, Combatant]:
    player, monster = await _generate_monster(vk_id)
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        player.satiety = max(0, player.satiety - 2)
        stats = await to_combat_stats(session, player)
        success = game.try_sneak(stats, monster)
        await repo.save(player)
    if not success:
        await BattleRepository().save(vk_id, monster)
    return success, player, monster


async def resolve_and_apply(vk_id: int, event_key: str, option_index: int) -> tuple[EventResult, Player]:
    '''Применить исход не-боевого события.'''
    event = EVENTS_BY_KEY[event_key]()
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        stats = await to_combat_stats(session, player)
        result, new_gold, new_hp = game.resolve_event(
            stats, player.gold, event, option_index,
        )
        player.gold = new_gold
        player.hp = new_hp
        await repo.save(player)
    return result, player


async def _end_battle(vk_id: int) -> None:
    '''Завершить бой: убрать монстра, сбросить кулдауны навыков и флаг зелья.'''
    await BattleRepository().delete(vk_id)
    await redis_client.delete(f'skill_cds:{vk_id}')
    await redis_client.delete(f'battle_potion:{vk_id}')


async def _victory(session, vk_id: int, player: Player, monster: Combatant,
                   player_hit: AttackResult, skill_name: str = '') -> BattleTurn:
    '''Монстр убит: начислить награды, выдать лут, открыть следующий этаж.'''
    await _end_battle(vk_id)
    multiplier = 5 if monster.is_guardian else 1
    trophies = (1 + player.current_floor // 2) * multiplier
    rep = (2 + player.current_floor) * multiplier
    if monster.is_guardian:
        player.max_floor = player.current_floor + 1
    player.trophies += trophies
    player.reputation += rep
    loot_name, loot_lost = await _grant_loot(
        session, player,
        game.roll_loot(monster.archetype_key, player.current_floor, monster.is_guardian),
    )
    await session.commit()
    return BattleTurn(player, monster, player_hit, None, victory=True, trophies=trophies,
                      reputation=rep, loot_name=loot_name, loot_lost=loot_lost, skill_name=skill_name)


async def _defeat(session, vk_id: int, player: Player, monster: Combatant,
                  player_hit: AttackResult, monster_hit: AttackResult | None,
                  skill_name: str = '') -> BattleTurn:
    '''Игрок погиб: травма, блок смерти, сброс счётчика Хранителя.'''
    await _end_battle(vk_id)
    lost = apply_death_penalty(player)
    await session.commit()
    await DeathRepository().mark_death(vk_id)
    await GuardianRepository().reset(vk_id)
    return BattleTurn(player, monster, player_hit, monster_hit, defeat=True, lost_stat=lost, skill_name=skill_name)


async def do_attack(vk_id: int) -> BattleTurn:
    '''Атаковать — обмен ударами.'''
    await redis_client.delete(f'battle_potion:{vk_id}')

    raw = await redis_client.get(f'skill_cds:{vk_id}')
    if raw:
        cds = json.loads(raw)
        cds = {k: v - 1 for k, v in cds.items() if v > 1}
        if cds:
            await redis_client.set(f'skill_cds:{vk_id}', json.dumps(cds))
        else:
            await redis_client.delete(f'skill_cds:{vk_id}')

    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)

        if monster is None:
            return BattleTurn(player=player, monster=None, player_hit=AttackResult(False, 0, False), monster_hit=None)

        stats = await to_combat_stats(session, player)
        player_hit, new_monster_hp = game.player_attack(stats, monster)
        monster.hp = new_monster_hp

        if monster.hp <= 0:
            return await _victory(session, vk_id, player, monster, player_hit)

        monster_hit, new_player_hp = game.monster_attack(stats, monster)
        player.hp = new_player_hp

        if player.hp <= 0:
            return await _defeat(session, vk_id, player, monster, player_hit, monster_hit)

        await repo.save(player)
        await battle_repo.save(vk_id, monster)
        return BattleTurn(player, monster, player_hit, monster_hit)


async def do_flee(vk_id: int) -> BattleTurn:
    '''Побег — попытка сбежать.'''
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)

        if monster is None:
            return BattleTurn(player=player, monster=None, player_hit=AttackResult(False, 0, False), monster_hit=None)

        player.satiety = max(0, player.satiety - 5)
        stats = await to_combat_stats(session, player)

        if game.try_flee(stats, monster):
            await _end_battle(vk_id)
            await repo.save(player)
            return BattleTurn(player, None, AttackResult(False, 0, False), None, fled=True)

        monster_hit, new_player_hp = game.monster_attack(stats, monster)
        player.hp = new_player_hp

        if player.hp <= 0:
            return await _defeat(session, vk_id, player, monster, AttackResult(False, 0, False), monster_hit)

        await repo.save(player)
        await battle_repo.save(vk_id, monster)
        return BattleTurn(player, monster, AttackResult(False, 0, False), monster_hit)


async def death_remaining(vk_id: int) -> int | None:
    return await DeathRepository().remaining(vk_id)


async def start_rest(vk_id: int) -> tuple[RestStatus, Player, int]:
    '''Начать отдых. Возвращает (статус, player, delay): RestStatus.DEAD | FULL | RESTING.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        remaining = await DeathRepository().remaining(vk_id)
        if remaining is not None:
            return RestStatus.DEAD, player, 0
        max_hp = combat.max_hp(player.endurance, player.trauma_count, await passive_hp_bonus(session, player.id))
        if player.hp >= max_hp:
            return RestStatus.FULL, player, 0
        hp_pct = round(player.hp / max_hp * 100)
    delay = 5 + (100 - hp_pct) // 10
    await ActionRepository().set_busy(vk_id, delay)
    return RestStatus.RESTING, player, delay


async def complete_rest(vk_id: int) -> Player | None:
    '''Завершить отдых: восстановить HP.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            return None
        max_hp = combat.max_hp(player.endurance, player.trauma_count, await passive_hp_bonus(session, player.id))
        player.hp = max_hp
        await repo.save(player)
        return player


async def cancel_rest(vk_id: int) -> None:
    await ActionRepository().clear(vk_id)


async def resurrect_player(vk_id: int) -> Player | None:
    '''Воскресить: HP = 5% от максимума, сытость −30 (смерть истощает).'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None or player.hp > 0:
            return None
        max_hp = combat.max_hp(player.endurance, player.trauma_count, await passive_hp_bonus(session, player.id))
        player.hp = max(1, round(max_hp * 0.05))
        player.satiety = max(0, player.satiety - 30)
        await repo.save(player)
        return player


async def eat_food(vk_id: int) -> tuple[EatStatus, Player]:
    '''Поесть: −15 золота, полная сытость. Возвращает (статус, player): EatStatus.FULL | NO_GOLD | OK.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        if player.satiety >= 100:
            return EatStatus.FULL, player
        if player.gold < 15:
            return EatStatus.NO_GOLD, player
        player.gold -= 15
        player.satiety = 100
        await repo.save(player)
        return EatStatus.OK, player


async def is_event_pending(vk_id: int) -> bool:
    return await EventRepository().is_pending(vk_id)


async def buy_stat(vk_id: int, stat_field: str) -> tuple[BuyStatus, Player]:
    '''Покупка +1 к первичной стате за репутацию. Цена растёт навсегда (счётчик покупок).
    Возвращает (статус, player): BuyStatus.OK | NO_REPUTATION.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        purchases = getattr(player, stat_field + '_purchases')
        price = (purchases + 1) * 50
        if player.reputation < price:
            return BuyStatus.NO_REPUTATION, player
        player.reputation -= price
        setattr(player, stat_field, getattr(player, stat_field) + 1)
        setattr(player, stat_field + '_purchases', purchases + 1)
        await repo.save(player)
        return BuyStatus.OK, player


STAT_DISPLAY = {'strength': 'Силу', 'agility': 'Ловкость', 'endurance': 'Выносливость'}


def apply_death_penalty(player: Player) -> str | None:
    '''Последствия смерти: травма + 25% потеря одной первичной статы.
    Возвращает название потерянного стата (или None).'''
    player.trauma_count += 1
    player.hp = 0
    if random.random() < 0.25:
        stat = random.choice(list(STAT_DISPLAY))
        current = getattr(player, stat)
        if current > 5:
            setattr(player, stat, current - 1)
            return STAT_DISPLAY[stat]
    return None


async def is_trauma_free_available(vk_id: int) -> bool:
    return await TraumaRepository().is_free_available(vk_id)


async def remove_trauma(vk_id: int) -> tuple[TraumaStatus, Player]:
    '''Снять все травмы: раз в 12 часов бесплатно, иначе за 50 репутации.
    Возвращает (статус, player): TraumaStatus.FREE | PAID | NO_TRAUMA | NO_REPUTATION.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        if player.trauma_count <= 0:
            return TraumaStatus.NO_TRAUMA, player
        if await TraumaRepository().is_free_available(vk_id):
            player.trauma_count = 0
            player.hp = combat.max_hp(player.endurance, 0, await passive_hp_bonus(session, player.id))
            await repo.save(player)
            await TraumaRepository().mark_free_used(vk_id)
            return TraumaStatus.FREE, player
        if player.reputation < 50:
            return TraumaStatus.NO_REPUTATION, player
        player.reputation -= 50
        player.trauma_count = 0
        player.hp = combat.max_hp(player.endurance, 0, await passive_hp_bonus(session, player.id))
        await repo.save(player)
        return TraumaStatus.PAID, player


async def get_potions(vk_id: int) -> list[dict]:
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
        return [
            {'item_id': inv.item_id, 'name': item.name, 'quantity': inv.quantity}
            for inv, item in rows
        ]


async def use_potion(vk_id: int, item_id: int) -> tuple[PotionStatus, Player | None, int]:
    '''Использовать зелье по item_id. Возвращает (статус, игрок, вылечено).'''
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            return PotionStatus.NO_PLAYER, None, 0

        used = await redis_client.get(f'battle_potion:{vk_id}')
        if used is not None:
            return PotionStatus.ALREADY_USED, player, 0

        item = (await session.execute(select(Item).where(Item.id == item_id))).scalar_one_or_none()
        if item is None or item.type != 'consumable':
            return PotionStatus.NO_ITEM, player, 0

        inv = (await session.execute(
            select(InventoryItem).where(
                InventoryItem.player_id == player.id,
                InventoryItem.item_id == item_id,
            )
        )).scalars().first()
        if inv is None:
            return PotionStatus.NO_ITEM, player, 0

        effects = item.effects or {}
        max_hp = combat.max_hp(player.endurance, player.trauma_count, await passive_hp_bonus(session, player.id))
        healed = 0
        if 'heal_percent' in effects:
            heal = round(max_hp * effects['heal_percent'] / 100)
            healed = max(0, min(heal, max_hp - player.hp))
            player.hp = min(player.hp + heal, max_hp)

        if inv.quantity <= 1:
            await session.delete(inv)
        else:
            inv.quantity -= 1

        await session.commit()
        await redis_client.set(f'battle_potion:{vk_id}', '1')
        return PotionStatus.OK, player, healed


async def get_active_skills(vk_id: int) -> list[dict]:
    '''Активные навыки игрока (из слотов).'''
    async with async_session() as session:
        player = await PlayerRepository(session).get_by_vk_id(vk_id)
        if player is None:
            return []
        rows = (await session.execute(
            select(SkillSlot, Skill)
            .join(Skill, SkillSlot.skill_id == Skill.id)
            .where(SkillSlot.player_id == player.id, SkillSlot.slot_type == 'active')
        )).all()
        return [
            {'skill_id': slot.skill_id, 'name': skill.name, 'effects': skill.effects or {}}
            for slot, skill in rows
        ]


async def use_skill(vk_id: int, skill_id: int) -> BattleTurn:
    '''Использовать активный навык в бою.'''
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)

        if monster is None:
            return BattleTurn(player=player, monster=None, player_hit=AttackResult(False, 0, False), monster_hit=None)

        slot = (await session.execute(
            select(SkillSlot).where(
                SkillSlot.player_id == player.id,
                SkillSlot.slot_type == 'active',
                SkillSlot.skill_id == skill_id,
            )
        )).scalar_one_or_none()
        if slot is None:
            return BattleTurn(player=player, monster=monster, player_hit=AttackResult(False, 0, False), monster_hit=None)

        skill = (await session.execute(select(Skill).where(Skill.id == skill_id))).scalar_one()

        raw = await redis_client.get(f'skill_cds:{vk_id}')
        cds = json.loads(raw) if raw else {}
        remaining = cds.get(str(skill_id), 0)
        if remaining > 0:
            return BattleTurn(player, monster, AttackResult(False, 0, False), None,
                              on_cooldown=True, cooldown_remaining=remaining, skill_name=skill.name)

        stats = await to_combat_stats(session, player)
        player_hit, new_monster_hp = game.player_skill_attack(stats, monster, skill.effects or {})
        monster.hp = new_monster_hp

        cooldown = (skill.effects or {}).get('cooldown', 0)
        if cooldown > 0:
            cds[str(skill_id)] = cooldown
            await redis_client.set(f'skill_cds:{vk_id}', json.dumps(cds))

        if monster.hp <= 0:
            return await _victory(session, vk_id, player, monster, player_hit, skill_name=skill.name)

        monster_hit, new_player_hp = game.monster_attack(stats, monster)
        player.hp = new_player_hp

        if player.hp <= 0:
            return await _defeat(session, vk_id, player, monster, player_hit, monster_hit, skill_name=skill.name)

        await repo.save(player)
        await battle_repo.save(vk_id, monster)
        return BattleTurn(player, monster, player_hit, monster_hit, skill_name=skill.name)