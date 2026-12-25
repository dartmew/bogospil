from dataclasses import dataclass

from sqlalchemy import select
from typing import NamedTuple

from app.domain import game
from app.application.combat_stats import to_combat_stats, to_domain_archetype
from app.application.inventory import _grant_loot
from app.application.players import _get_or_create_player, get_or_create_player, apply_death_penalty
from app.domain.engine import AttackResult, Combatant
from app.domain.events import ALL_EVENTS, EventResult
from app.infrastructure.ascent_repository import AscentRepository
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.db import async_session
from app.infrastructure.events import publish_event
from app.infrastructure.models import Archetype as ORMArchetype, Player, Skill, SkillSlot
from app.infrastructure.repositories import PlayerRepository
from app.infrastructure.death_repository import DeathRepository
from app.infrastructure.guardian_repository import GuardianRepository
from app.infrastructure.skill_cooldown_repository import SkillCooldownRepository
from app.infrastructure.battle_potion_repository import BattlePotionRepository


class SkillInfo(NamedTuple):
    skill_id: int
    name: str
    effects: dict


EVENTS_BY_KEY = {cls.key: cls for cls in ALL_EVENTS}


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
    burn_damage: int = 0
    retaliation_damage: int = 0
    counter_damage: int = 0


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


async def start_battle_from_event(vk_id: int) -> tuple[Player, Combatant]:
    '''Сражаться: начать бой.'''
    player, monster = await _generate_monster(vk_id)
    await BattleRepository().save(vk_id, monster)
    return player, monster


async def start_rest_ambush(vk_id: int) -> tuple[Player, Combatant]:
    '''Нападение при отдыхе: только обычный монстр, без Хранителя.'''
    player = await get_or_create_player(vk_id)
    async with async_session() as session:
        orm_archetypes = list((await session.execute(select(ORMArchetype))).scalars().all())
        monster = game.start_battle(player.current_floor, [to_domain_archetype(a) for a in orm_archetypes])
    await BattleRepository().save(vk_id, monster)
    return player, monster


async def start_mimic_battle(vk_id: int) -> tuple[Player, Combatant]:
    '''Мимик из открытого сундука: начать бой с ним и сохранить его в активный бой.'''
    player = await get_or_create_player(vk_id)
    monster = game.start_mimic_battle(player.current_floor)
    await BattleRepository().save(vk_id, monster)
    return player, monster


async def try_sneak(vk_id: int) -> tuple[bool, Player, Combatant]:
    player, monster = await _generate_monster(vk_id)
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        player.satiety = max(0, player.satiety - 2)
        stats = await to_combat_stats(session, player)
        success = game.try_sneak(stats, monster)
        await session.commit()
    if not success:
        await BattleRepository().save(vk_id, monster)
    return success, player, monster


async def resolve_and_apply(vk_id: int, event_key: str, option_index: int) -> tuple[EventResult, Player]:
    '''Применить исход не-боевого события.'''
    event = EVENTS_BY_KEY[event_key]()
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        stats = await to_combat_stats(session, player)
        result, new_gold, new_hp = game.resolve_event(
            stats, player.gold, event, option_index,
        )
        player.gold = new_gold
        player.hp = new_hp
        await session.commit()
    return result, player


async def _end_battle(vk_id: int) -> None:
    '''Завершить бой: убрать монстра, сбросить кулдауны навыков и флаг зелья.'''
    await BattleRepository().delete(vk_id)
    await SkillCooldownRepository().clear(vk_id)
    await BattlePotionRepository().clear(vk_id)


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
    loot_names: list[str] = []
    loot_lost = False
    if monster.is_guardian:
        # Особый дроп Хранителя — Небесное ядро, всегда в дополнение к обычной награде.
        core_name, core_lost = await _grant_loot(session, player, game.GUARDIAN_BONUS_LOOT)
        if core_name:
            loot_names.append(core_name)
        loot_lost = loot_lost or core_lost
    rolled_name, rolled_lost = await _grant_loot(
        session, player,
        game.roll_loot(monster.archetype_key, player.current_floor, monster.is_guardian),
    )
    if rolled_name:
        loot_names.append(rolled_name)
    loot_lost = loot_lost or rolled_lost
    loot_name = ', '.join(loot_names)
    await session.commit()
    if monster.is_guardian:
        await AscentRepository().set(vk_id)
    await publish_event('victory', vk_id, {
        'monster': monster.name,
        'guardian': monster.is_guardian,
        'trophies': trophies,
        'reputation': rep,
        'loot': loot_name,
    })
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
    await publish_event('defeat', vk_id, {'monster': monster.name, 'lost_stat': lost})
    return BattleTurn(player, monster, player_hit, monster_hit, defeat=True, lost_stat=lost, skill_name=skill_name)


async def do_attack(vk_id: int) -> BattleTurn:
    '''Атаковать — обмен ударами.'''
    await BattlePotionRepository().clear(vk_id)
    await SkillCooldownRepository().tick(vk_id)

    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)

        if monster is None:
            return BattleTurn(player=player, monster=None, player_hit=AttackResult(False, 0, False), monster_hit=None)

        stats = await to_combat_stats(session, player)
        was_burning = monster.burn_turns > 0
        player_hit, new_monster_hp = game.player_attack(stats, monster)
        monster.hp = new_monster_hp
        burn_damage = game.tick_burn(monster) if monster.hp > 0 and was_burning else 0

        if monster.hp <= 0:
            turn = await _victory(session, vk_id, player, monster, player_hit)
            turn.burn_damage = burn_damage
            return turn

        monster_hit, new_player_hp = game.monster_attack(stats, monster)
        player.hp = new_player_hp

        if player.hp <= 0:
            turn = await _defeat(session, vk_id, player, monster, player_hit, monster_hit)
            turn.burn_damage = burn_damage
            return turn

        reflected, countered = game.enemy_phase_passives(stats, monster, monster_hit, player.hp)
        if monster.hp <= 0:
            turn = await _victory(session, vk_id, player, monster, player_hit)
            turn.monster_hit = monster_hit
            turn.burn_damage = burn_damage
            turn.retaliation_damage = reflected
            turn.counter_damage = countered
            return turn

        await session.commit()
        await battle_repo.save(vk_id, monster)
        await publish_event('attack', vk_id, {
            'monster': monster.name,
            'player_damage': player_hit.damage,
            'player_crit': player_hit.crit,
            'monster_damage': monster_hit.damage if monster_hit else 0,
            'player_hp': player.hp,
            'monster_hp': monster.hp,
        })
        return BattleTurn(player, monster, player_hit, monster_hit, burn_damage=burn_damage,
                          retaliation_damage=reflected, counter_damage=countered)


async def do_flee(vk_id: int) -> BattleTurn:
    '''Побег — попытка сбежать.'''
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)

        if monster is None:
            return BattleTurn(player=player, monster=None, player_hit=AttackResult(False, 0, False), monster_hit=None)

        player.satiety = max(0, player.satiety - 5)
        stats = await to_combat_stats(session, player)

        if game.try_flee(stats, monster):
            await _end_battle(vk_id)
            await session.commit()
            await publish_event('flee', vk_id, {'monster': monster.name, 'success': True})
            return BattleTurn(player, None, AttackResult(False, 0, False), None, fled=True)

        monster_hit, new_player_hp = game.monster_attack(stats, monster)
        player.hp = new_player_hp

        if player.hp <= 0:
            return await _defeat(session, vk_id, player, monster, AttackResult(False, 0, False), monster_hit)

        await session.commit()
        await battle_repo.save(vk_id, monster)
        await publish_event('flee', vk_id, {'monster': monster.name, 'success': False})
        return BattleTurn(player, monster, AttackResult(False, 0, False), monster_hit)


async def get_active_skills(vk_id: int) -> list[SkillInfo]:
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
        return [SkillInfo(slot.skill_id, skill.name, skill.effects or {}) for slot, skill in rows]


async def use_skill(vk_id: int, skill_id: int) -> BattleTurn:
    '''Использовать активный навык в бою.'''
    await SkillCooldownRepository().tick(vk_id)
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)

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

        cds = await SkillCooldownRepository().get(vk_id)
        remaining = cds.get(str(skill_id), 0)
        if remaining > 0:
            return BattleTurn(player, monster, AttackResult(False, 0, False), None,
                              on_cooldown=True, cooldown_remaining=remaining, skill_name=skill.name)

        stats = await to_combat_stats(session, player)
        effects = skill.effects or {}
        was_burning = monster.burn_turns > 0
        player_hit, new_monster_hp = game.player_skill_attack(stats, monster, skill.effects or {})
        monster.hp = new_monster_hp

        cooldown = effects.get('cooldown', 0)
        if cooldown > 0:
            cds[str(skill_id)] = cooldown
            await SkillCooldownRepository().save(vk_id, cds)

        burn_damage = game.tick_burn(monster) if monster.hp > 0 and was_burning else 0
        if monster.hp <= 0:
            turn = await _victory(session, vk_id, player, monster, player_hit, skill_name=skill.name)
            turn.burn_damage = burn_damage
            return turn

        new_burn_turns = int(effects.get('burn_turns', 0)) if player_hit.hit else 0
        if new_burn_turns and monster.hp > 0:
            monster.burn_turns = new_burn_turns
            monster.burn_damage = max(1, round(player_hit.damage * effects.get('burn_percent', 30) / 100))

        monster_hit, new_player_hp = game.monster_attack(stats, monster)
        player.hp = new_player_hp

        if player.hp <= 0:
            turn = await _defeat(session, vk_id, player, monster, player_hit, monster_hit, skill_name=skill.name)
            turn.burn_damage = burn_damage
            return turn

        reflected, countered = game.enemy_phase_passives(stats, monster, monster_hit, player.hp)
        if monster.hp <= 0:
            turn = await _victory(session, vk_id, player, monster, player_hit, skill_name=skill.name)
            turn.monster_hit = monster_hit
            turn.burn_damage = burn_damage
            turn.retaliation_damage = reflected
            turn.counter_damage = countered
            return turn

        await session.commit()
        await battle_repo.save(vk_id, monster)
        await publish_event('skill', vk_id, {
            'skill': skill.name,
            'monster': monster.name,
            'damage': player_hit.damage,
        })
        return BattleTurn(player, monster, player_hit, monster_hit, skill_name=skill.name,
                          burn_damage=burn_damage, retaliation_damage=reflected, counter_damage=countered)
