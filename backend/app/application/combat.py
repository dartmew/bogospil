from dataclasses import dataclass

from sqlalchemy import select
from typing import NamedTuple

from app.domain import game
from app.application.combat_stats import to_combat_stats, to_domain_archetype
from app.application.inventory import _grant_loot
from app.application.players import _get_or_create_player, get_or_create_player, apply_death_penalty
from app.application.training import award_training
from app.domain.engine import AttackResult, Combatant
from app.domain.events import ALL_EVENTS, EventResult
from app.infrastructure.ascent_repository import AscentRepository
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.db import async_session
from app.infrastructure.events import publish_event
from app.infrastructure.models import (
    Archetype as ORMArchetype, EquipmentSlot, Item, Player, Skill, SkillSlot,
)
from app.infrastructure.repositories import PlayerRepository
from app.infrastructure.death_repository import DeathRepository
from app.infrastructure.guardian_repository import GuardianRepository
from app.infrastructure.skill_cooldown_repository import SkillCooldownRepository
from app.infrastructure.battle_potion_repository import BattlePotionRepository
from app.infrastructure.training_repository import TrainingRepository
from app.infrastructure.battle_state_repository import BattleStateRepository


class SkillInfo(NamedTuple):
    skill_id: int
    name: str
    effects: dict


EVENTS_BY_KEY = {cls.key: cls for cls in ALL_EVENTS}
SKILL_TRAINING_STATS = {
    'attack': 'strength',
    'agility': 'agility',
    'spell': 'concentration',
    'fortitude': 'endurance',
}

SEAL_ACTION_NAMES = {'guard': 'Преграда', 'silence': 'Прерывание'}


async def get_equipped_seal(vk_id: int) -> str | None:
    '''Ключ Печати во второй руке: guard / silence либо None.'''
    async with async_session() as session:
        effects = (await session.execute(
            select(Item.effects)
            .join(EquipmentSlot, EquipmentSlot.item_id == Item.id)
            .join(Player, Player.id == EquipmentSlot.player_id)
            .where(Player.vk_id == vk_id, EquipmentSlot.slot == 'off_hand')
        )).scalar_one_or_none()
    return (effects or {}).get('seal') if effects else None


async def _monster_action_with_state(stats, monster: Combatant, vk_id: int) -> tuple[AttackResult, int, str]:
    '''Ход врага: активное умение, если готово и не наложены Оковы Ци, иначе базовая атака.

    Преграда блокирует только базовую атаку и не тратится на активное умение.
    '''
    state = BattleStateRepository()
    ability = game.monster_ability(monster)
    silenced = await state.silence_turns(vk_id) > 0
    ward_percent = await state.ward_damage_reduction(vk_id)
    if ability is not None and monster.ability_cooldown <= 0 and not silenced:
        hit, new_hp = game.monster_attack(stats, monster)
        if hit.hit:
            hit = AttackResult(True, round(hit.damage * ability.damage_mult), hit.crit)
            if ward_percent:
                hit = AttackResult(
                    True, max(1, round(hit.damage * (100 - ward_percent) / 100)), hit.crit,
                )
            new_hp = max(0, stats.hp - hit.damage)
        monster.ability_cooldown = ability.cooldown
        return hit, new_hp, ability.name

    if monster.ability_cooldown > 0:
        monster.ability_cooldown -= 1
    if await state.consume_guard_pending(vk_id):
        return AttackResult(hit=False, damage=0, crit=False, blocked=True), stats.hp, 'Атака'
    hit, new_hp = game.monster_attack(stats, monster)
    if hit.hit and ward_percent:
        hit = AttackResult(
            True, max(1, round(hit.damage * (100 - ward_percent) / 100)), hit.crit,
        )
        new_hp = max(0, stats.hp - hit.damage)
    return hit, new_hp, 'Атака'


async def _finish_player_turn(vk_id: int) -> None:
    await BattleStateRepository().finish_enemy_turn(vk_id)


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
    seal_used: str = ''
    seal_error: str = ''
    noncombat_spent: bool = False
    monster_action_name: str = 'Атака'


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
    await BattleStateRepository().reset_battle(vk_id)
    return player, monster


async def start_rest_ambush(vk_id: int) -> tuple[Player, Combatant]:
    '''Нападение при отдыхе: только обычный монстр, без Хранителя.'''
    player = await get_or_create_player(vk_id)
    async with async_session() as session:
        orm_archetypes = list((await session.execute(select(ORMArchetype))).scalars().all())
        monster = game.start_battle(player.current_floor, [to_domain_archetype(a) for a in orm_archetypes])
    await BattleRepository().save(vk_id, monster)
    await BattleStateRepository().reset_battle(vk_id)
    return player, monster


async def start_mimic_battle(vk_id: int) -> tuple[Player, Combatant]:
    '''Мимик из открытого сундука: начать бой с ним и сохранить его в активный бой.'''
    player = await get_or_create_player(vk_id)
    monster = game.start_mimic_battle(player.current_floor)
    await BattleRepository().save(vk_id, monster)
    await BattleStateRepository().reset_battle(vk_id)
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
        await BattleStateRepository().reset_battle(vk_id)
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
    await TrainingRepository().clear(vk_id)
    await BattleStateRepository().reset_battle(vk_id)


async def _award_monster_phase_training(session, vk_id: int, player: Player,
                                         monster_hit: AttackResult | None) -> None:
    '''Уклонение тренирует Ловкость, пережитый удар — Выносливость.'''
    if monster_hit is None:
        return
    if monster_hit.hit or monster_hit.blocked:
        await award_training(session, player, vk_id, 'endurance')
    else:
        await award_training(session, player, vk_id, 'agility')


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
    core_name, core_lost = await _grant_loot(
        session, player, 'beast_core', quantity=game.beast_core_reward(player.current_floor),
    )
    if core_name:
        loot_names.append(core_name)
    loot_lost = loot_lost or core_lost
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
        if player_hit.hit:
            await award_training(session, player, vk_id, 'strength')
        burn_damage = game.tick_burn(monster) if monster.hp > 0 and was_burning else 0

        if monster.hp <= 0:
            turn = await _victory(session, vk_id, player, monster, player_hit)
            turn.burn_damage = burn_damage
            return turn

        monster_hit, new_player_hp, monster_action = await _monster_action_with_state(stats, monster, vk_id)
        player.hp = new_player_hp

        if player.hp <= 0:
            turn = await _defeat(session, vk_id, player, monster, player_hit, monster_hit)
            turn.burn_damage = burn_damage
            turn.monster_action_name = monster_action
            return turn

        await _award_monster_phase_training(session, vk_id, player, monster_hit)
        reflected, countered = game.enemy_phase_passives(stats, monster, monster_hit, player.hp)
        if monster.hp <= 0:
            turn = await _victory(session, vk_id, player, monster, player_hit)
            turn.monster_hit = monster_hit
            turn.burn_damage = burn_damage
            turn.retaliation_damage = reflected
            turn.counter_damage = countered
            turn.monster_action_name = monster_action
            return turn

        await session.commit()
        await battle_repo.save(vk_id, monster)
        await _finish_player_turn(vk_id)
        await publish_event('attack', vk_id, {
            'monster': monster.name,
            'player_damage': player_hit.damage,
            'player_crit': player_hit.crit,
            'monster_damage': monster_hit.damage if monster_hit else 0,
            'player_hp': player.hp,
            'monster_hp': monster.hp,
        })
        return BattleTurn(player, monster, player_hit, monster_hit, burn_damage=burn_damage,
                          retaliation_damage=reflected, counter_damage=countered,
                          monster_action_name=monster_action)


async def do_flee(vk_id: int) -> BattleTurn:
    '''Побег — небоевое действие. При неудаче боевое действие ещё доступно.'''
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)

        if monster is None:
            return BattleTurn(player=player, monster=None, player_hit=AttackResult(False, 0, False), monster_hit=None)

        if await BattleStateRepository().is_noncombat_used(vk_id):
            return BattleTurn(player, monster, AttackResult(False, 0, False), None, noncombat_spent=True)

        player.satiety = max(0, player.satiety - 5)
        stats = await to_combat_stats(session, player)

        if game.try_flee(stats, monster):
            await _end_battle(vk_id)
            await session.commit()
            await publish_event('flee', vk_id, {'monster': monster.name, 'success': True})
            return BattleTurn(player, None, AttackResult(False, 0, False), None, fled=True)

        await BattleStateRepository().mark_noncombat_used(vk_id)
        await session.commit()
        await publish_event('flee', vk_id, {'monster': monster.name, 'success': False})
        return BattleTurn(player, monster, AttackResult(False, 0, False), None)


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
        ward_percent = int(effects.get('ward_percent', 0))
        ward_turns = int(effects.get('ward_turns', 0))
        if ward_percent > 0 and ward_turns > 0:
            await BattleStateRepository().set_ward(vk_id, ward_turns, ward_percent)
            player_hit = AttackResult(False, 0, False)
        else:
            player_hit, new_monster_hp = game.player_skill_attack(stats, monster, effects)
            monster.hp = new_monster_hp
        if player_hit.hit:
            training_stat = SKILL_TRAINING_STATS.get(effects.get('power', ''))
            if training_stat:
                await award_training(session, player, vk_id, training_stat)
            if effects.get('consume_burn') and monster.burn_turns > 0:
                monster.burn_turns = 0
                monster.burn_damage = 0

        cooldown = effects.get('cooldown', 0)
        if cooldown > 0:
            cooldown = max(1, cooldown + int((stats.passives or {}).get('cooldown_delta', 0)))
            cds[str(skill_id)] = cooldown
            await SkillCooldownRepository().save(vk_id, cds)

        burn_damage = game.tick_burn(monster) if monster.hp > 0 and was_burning else 0
        if monster.hp <= 0:
            turn = await _victory(session, vk_id, player, monster, player_hit, skill_name=skill.name)
            turn.burn_damage = burn_damage
            return turn

        new_burn_turns = int(effects.get('burn_turns', 0)) if player_hit.hit else 0
        if new_burn_turns > 0:
            new_burn_turns = max(1, new_burn_turns + int((stats.passives or {}).get('burn_turns_bonus', 0)))
        if new_burn_turns and monster.hp > 0:
            monster.burn_turns = new_burn_turns
            monster.burn_damage = max(1, round(player_hit.damage * effects.get('burn_percent', 30) / 100))

        monster_hit, new_player_hp, monster_action = await _monster_action_with_state(stats, monster, vk_id)
        player.hp = new_player_hp

        if player.hp <= 0:
            turn = await _defeat(session, vk_id, player, monster, player_hit, monster_hit, skill_name=skill.name)
            turn.burn_damage = burn_damage
            turn.monster_action_name = monster_action
            return turn

        await _award_monster_phase_training(session, vk_id, player, monster_hit)
        reflected, countered = game.enemy_phase_passives(stats, monster, monster_hit, player.hp)
        if monster.hp <= 0:
            turn = await _victory(session, vk_id, player, monster, player_hit, skill_name=skill.name)
            turn.monster_hit = monster_hit
            turn.burn_damage = burn_damage
            turn.retaliation_damage = reflected
            turn.counter_damage = countered
            turn.monster_action_name = monster_action
            return turn

        await session.commit()
        await battle_repo.save(vk_id, monster)
        await _finish_player_turn(vk_id)
        await publish_event('skill', vk_id, {
            'skill': skill.name,
            'monster': monster.name,
            'damage': player_hit.damage,
        })
        return BattleTurn(player, monster, player_hit, monster_hit, skill_name=skill.name,
                          burn_damage=burn_damage, retaliation_damage=reflected, counter_damage=countered,
                          monster_action_name=monster_action)


async def use_seal(vk_id: int, seal_kind: str) -> BattleTurn:
    '''Небоевое действие Печати: guard — Преграда, silence — Оковы Ци.

    Тратит общий небоевой слот и заряд за бой, но не завершает ход:
    монстр ответит только после выбранного боевого действия.
    '''
    if seal_kind not in SEAL_ACTION_NAMES:
        raise ValueError(f'Unknown seal action: {seal_kind}')
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)
    async with async_session() as session:
        player = await _get_or_create_player(session, vk_id)
        empty_hit = AttackResult(False, 0, False)
        if monster is None:
            return BattleTurn(player, None, empty_hit, None)
        state = BattleStateRepository()
        if await state.is_noncombat_used(vk_id):
            return BattleTurn(player, monster, empty_hit, None, noncombat_spent=True)
        if await get_equipped_seal(vk_id) != seal_kind:
            return BattleTurn(player, monster, empty_hit, None,
                              seal_error='В руке нет подходящей Печати.')
        if await state.is_seal_used(vk_id, seal_kind):
            return BattleTurn(player, monster, empty_hit, None,
                              seal_error='Заряд этой Печати на этот бой уже исчерпан.')

        await state.mark_noncombat_used(vk_id)
        await state.mark_seal_used(vk_id, seal_kind)
        if seal_kind == 'guard':
            await state.set_guard_pending(vk_id)
        else:
            await state.set_silence_turns(vk_id, 1)

        # Сессия только читает игрока; ход и бой не меняются до боевого действия.
        await publish_event('seal', vk_id, {'seal': seal_kind, 'monster': monster.name})
        return BattleTurn(player, monster, empty_hit, None, seal_used=seal_kind)
