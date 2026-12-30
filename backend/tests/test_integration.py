import asyncio
import random
from datetime import timedelta
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.adapters.moderation.router import GrantItemIn, grant_item
from app.application import combat, economy, pavilion, progression, shop, stances
from app.application.alchemy import get_beast_core_count, smelt_beast_cores
from app.application.combat import (
    _victory, do_attack, start_battle_from_event, start_mimic_battle, start_rest_ambush, use_skill,
)
from app.application.combat_stats import get_player_passive_bonuses, max_hp_for, to_combat_stats
from app.application.cultivation import CULTIVATION_LEVEL_REQUIRED, CULTIVATION_PRICES
from app.application.food import FOOD_BY_KEY, active_food_buff, utc_now
from app.application.skills import next_passive_slot_price
from app.application.inventory import (
    INVENTORY_CAPACITY, add_item_to_inventory, inventory_cells_used,
    remove_item_from_inventory, ring_capacity,
)
from app.application.players import apply_death_penalty, get_or_create_player
from app.application.training import TRAINING_BATTLE_CAP, award_training
from app.application.statuses import (
    BuyStatus, EatStatus, PavilionStatus, PotionStatus, RestStatus, RingUpgradeStatus,
    ShopStatus, SkillSlotStatus,
)
from app.application.statuses import StanceStatus
from app.adapters.vkbot.art import art_attachment
from app.adapters.vkbot.handlers import movement as movement_handlers
from app.domain import game as game_domain
from app.domain.engine import AttackResult, Combatant
from app.infrastructure.ascent_repository import AscentRepository
from app.infrastructure.battle_potion_repository import BattlePotionRepository
from app.infrastructure.battle_state_repository import BattleStateRepository
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.action_repository import ActionRepository
from app.infrastructure.db import async_session, engine
from app.infrastructure.guardian_repository import GuardianRepository
from app.infrastructure.models import EquipmentSlot, InventoryItem, Item, Player, Skill, SkillSlot
from app.infrastructure.redis import redis_client
from app.infrastructure.skill_cooldown_repository import SkillCooldownRepository
from app.infrastructure.training_repository import TrainingRepository

TEST_VK_ID = 900000001


async def _cleanup_db() -> None:
    '''Удалить тестового игрока (каскадом инвентарь/слоты) и Redis-ключи.'''
    async with async_session() as session:
        player = (await session.execute(
            select(Player).where(Player.vk_id == TEST_VK_ID)
        )).scalar_one_or_none()
        if player is not None:
            await session.delete(player)
            await session.commit()
    await BattleRepository().delete(TEST_VK_ID)
    await GuardianRepository().reset(TEST_VK_ID)
    await SkillCooldownRepository().clear(TEST_VK_ID)
    await BattlePotionRepository().clear(TEST_VK_ID)
    await ActionRepository().clear(TEST_VK_ID)
    await AscentRepository().clear(TEST_VK_ID)
    await TrainingRepository().clear(TEST_VK_ID)
    await BattleStateRepository().reset_battle(TEST_VK_ID)


async def _dispose_pools() -> None:
    '''Сбросить пулы соединений (они привязаны к текущему циклу событий).'''
    await engine.dispose()
    await redis_client.connection_pool.disconnect()


def run_test(scenario) -> None:
    '''Запустить async-сценарий в одном цикле с очисткой до/после.'''
    async def wrapper():
        await _cleanup_db()
        try:
            await scenario()
        finally:
            await _cleanup_db()
            await _dispose_pools()

    asyncio.run(wrapper())


async def _item_by_key(session, key: str) -> Item | None:
    return (await session.execute(select(Item).where(Item.key == key))).scalar_one_or_none()


async def _item_id(key: str) -> int | None:
    async with async_session() as session:
        return (await session.execute(select(Item.id).where(Item.key == key))).scalar_one_or_none()


async def _inventory(player_id: int) -> dict[str, int]:
    async with async_session() as session:
        rows = (await session.execute(
            select(Item.key, InventoryItem.quantity)
            .join(InventoryItem, InventoryItem.item_id == Item.id)
            .where(InventoryItem.player_id == player_id)
        )).all()
        return {key: qty for key, qty in rows}


def test_get_or_create_player_grants_starting_kit(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        inv = await _inventory(player.id)
        assert inv.get('potion_hp') == 2
        assert inv.get('sword_t1') == 1
        assert inv.get('book_power_strike') == 1
    run_test(scenario)


def test_get_or_create_player_idempotent(db_ready):
    async def scenario():
        p1 = await get_or_create_player(TEST_VK_ID)
        p2 = await get_or_create_player(TEST_VK_ID)
        assert p1.id == p2.id
        inv = await _inventory(p1.id)
        assert inv.get('potion_hp') == 2   # стартовый набор не выдан дважды
    run_test(scenario)


def test_inventory_add_stack_and_remove(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            seed = await _item_by_key(session, 'perennial_seed')
            assert await add_item_to_inventory(session, player.id, seed) is True
            assert await add_item_to_inventory(session, player.id, seed) is True  # стек
            await session.commit()

            assert await remove_item_from_inventory(session, player.id, seed.id) is True
            assert await remove_item_from_inventory(session, player.id, seed.id) is True
            assert await remove_item_from_inventory(session, player.id, seed.id) is False  # больше нет
            await session.commit()
    run_test(scenario)


def test_smelt_beast_cores_success_and_failure(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            core = await _item_by_key(session, 'beast_core')
            session.add(InventoryItem(player_id=player.id, item_id=core.id, quantity=100))
            await session.commit()
        assert await get_beast_core_count(TEST_VK_ID) == 100

        failed = await smelt_beast_cores(TEST_VK_ID, rng=random.Random(0))   # 0.844 → провал
        assert failed.success is False
        assert failed.returned == 40
        assert failed.remaining_cores == 90
        assert await get_beast_core_count(TEST_VK_ID) == 90

        ok = await smelt_beast_cores(TEST_VK_ID, rng=random.Random(1))       # 0.134 → успех
        assert ok.success is True
        assert ok.gained == 1
        assert ok.remaining_cores == 40
        inv = await _inventory(player.id)
        assert inv.get('heavenly_core', 0) >= 1
    run_test(scenario)


def test_shop_offers_include_price_owned_and_sell_prices(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        offers = await shop.get_shop_offers(TEST_VK_ID)
        assert len(offers) == 1
        assert offers[0].key == 'potion_hp'
        assert offers[0].price == 150
        assert offers[0].owned == 2

        sell_offers = await shop.get_sell_offers(TEST_VK_ID)
        sword = next(offer for offer in sell_offers if offer.key == 'sword_t1')
        assert sword.price > 0
        assert sword.quantity == 1
    run_test(scenario)


def test_shop_buy_potion_success(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 300
            await session.commit()
        potion_id = await _item_id('potion_hp')

        result = await shop.buy_item(TEST_VK_ID, potion_id)

        assert result.status == ShopStatus.OK
        assert result.price == 150
        assert result.player.gold == 150
        assert (await _inventory(player.id))['potion_hp'] == 3
    run_test(scenario)


def test_shop_buy_not_enough_gold_keeps_inventory(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        potion_id = await _item_id('potion_hp')

        result = await shop.buy_item(TEST_VK_ID, potion_id)

        assert result.status == ShopStatus.NOT_ENOUGH_GOLD
        assert result.player.gold == 0
        assert (await _inventory(player.id))['potion_hp'] == 2
    run_test(scenario)


def test_shop_sell_item_adds_gold_and_removes_item(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        sword_id = await _item_id('sword_t1')

        result = await shop.sell_item(TEST_VK_ID, sword_id)

        assert result.status == ShopStatus.OK
        assert result.price == 10
        assert result.player.gold == 10
        assert 'sword_t1' not in await _inventory(player.id)
    run_test(scenario)


def test_shop_sell_missing_item(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        potion_id = await _item_id('potion_hp')
        async with async_session() as session:
            player = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            await remove_item_from_inventory(session, player.id, potion_id, quantity=2)
            await session.commit()

        result = await shop.sell_item(TEST_VK_ID, potion_id)

        assert result.status == ShopStatus.NOT_IN_INVENTORY
    run_test(scenario)


def test_pavilion_view_has_all_books_in_four_paths(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        view = await pavilion.get_pavilion_view(TEST_VK_ID)
        assert len(view.offers) == 19
        assert {offer.category for offer in view.offers} == set(pavilion.TECHNIQUE_CATEGORIES)
        assert len([o for o in view.offers if o.category == 'general']) == 6
        assert all((offer.gold_price, offer.core_price) == (5000, 100)
                   for offer in view.offers if offer.category == 'general')
        for category in ('mage', 'rogue', 'tank'):
            offers = (await pavilion.get_pavilion_view(TEST_VK_ID, category)).offers
            assert all((offer.gold_price, offer.core_price) == (10000, 200) for offer in offers)
        mage = await pavilion.get_pavilion_view(TEST_VK_ID, 'mage')
        assert {offer.key for offer in mage.offers} == {
            'fireball', 'ash_burst', 'flame_fan', 'living_fire', 'smoke_trail',
        }
        rogue = await pavilion.get_pavilion_view(TEST_VK_ID, 'rogue')
        assert {offer.key for offer in rogue.offers} == {
            'quick_stab', 'shadow_cut', 'weak_spot', 'shadow_reply',
        }
        tank = await pavilion.get_pavilion_view(TEST_VK_ID, 'tank')
        assert {offer.key for offer in tank.offers} == {
            'earth_weight', 'earth_cover', 'retaliation', 'stone_stamina',
        }
        assert all(offer.gold_price > 0 and offer.core_price > 0 for offer in view.offers)
        assert next(offer for offer in view.offers if offer.key == 'power_strike').owned == 1
    run_test(scenario)


def test_pavilion_buy_technique_requires_gold_and_cores_at_once(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 4999
            await session.commit()
        offers = (await pavilion.get_pavilion_view(TEST_VK_ID, 'general')).offers
        offer = next(offer for offer in offers if offer.key == 'crosswind')
        assert (offer.gold_price, offer.core_price) == (5000, 100)

        result = await pavilion.buy_technique(TEST_VK_ID, offer.item_id)
        assert result.status == PavilionStatus.NOT_ENOUGH_GOLD
        assert (result.gold_price, result.core_price) == (5000, 100)
        assert (await get_or_create_player(TEST_VK_ID)).gold == 4999
        assert 'book_crosswind' not in await _inventory(player.id)

        # Золота достаточно, но без 100 Ядер покупка всё равно не проходит.
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 5000
            await session.commit()
        result = await pavilion.buy_technique(TEST_VK_ID, offer.item_id)
        assert result.status == PavilionStatus.NOT_ENOUGH_CORES
        assert result.remaining_cores == 0
        fresh = await get_or_create_player(TEST_VK_ID)
        assert fresh.gold == 5000
        assert await get_beast_core_count(TEST_VK_ID) == 0
        assert 'book_crosswind' not in await _inventory(player.id)

        # Ровно 100 Ядер и 5000 золота — успешная покупка со списанием обоих.
        async with async_session() as session:
            core = await _item_by_key(session, 'beast_core')
            session.add(InventoryItem(player_id=player.id, item_id=core.id, quantity=100))
            await session.commit()
        result = await pavilion.buy_technique(TEST_VK_ID, offer.item_id)
        assert result.status == PavilionStatus.OK
        assert (result.gold_price, result.core_price) == (5000, 100)
        assert result.player.gold == 0
        assert result.remaining_cores == 0
        assert await get_beast_core_count(TEST_VK_ID) == 0
        assert (await _inventory(player.id))['book_crosswind'] == 1

        # Без Ядер повторная покупка не проходит и не списывает оставшееся золото.
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 5000
            await session.commit()
        again = await pavilion.buy_technique(TEST_VK_ID, offer.item_id)
        assert again.status == PavilionStatus.NOT_ENOUGH_CORES
        assert again.player.gold == 5000
        assert await get_beast_core_count(TEST_VK_ID) == 0
        assert (await _inventory(player.id))['book_crosswind'] == 1
    run_test(scenario)


def test_pavilion_full_backpack_does_not_charge(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 20000
            existing = (await session.execute(
                select(InventoryItem.item_id).where(InventoryItem.player_id == player.id)
            )).scalars().all()
            candidates = (await session.execute(
                select(Item).where(Item.id.notin_(existing)).order_by(Item.id)
            )).scalars().all()
            core = next(item for item in candidates if item.key == 'beast_core')
            others = [item for item in candidates if item.key not in ('beast_core', 'book_fireball')]
            for item in others[:INVENTORY_CAPACITY - len(existing) - 1]:
                session.add(InventoryItem(player_id=player.id, item_id=item.id, quantity=1))
            session.add(InventoryItem(player_id=player.id, item_id=core.id, quantity=300))
            await session.commit()
        offers = (await pavilion.get_pavilion_view(TEST_VK_ID)).offers
        offer = next(offer for offer in offers if offer.key == 'fireball')

        result = await pavilion.buy_technique(TEST_VK_ID, offer.item_id)
        assert result.status == PavilionStatus.INVENTORY_FULL
        assert (await get_or_create_player(TEST_VK_ID)).gold == 20000
        assert await get_beast_core_count(TEST_VK_ID) == 300
        assert 'book_fireball' not in await _inventory(player.id)
    run_test(scenario)


def test_combat_stats_equipment_and_passive(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            sword = await _item_by_key(session, 'sword_t1')
            tough = (await session.execute(select(Skill).where(Skill.key == 'toughness'))).scalar_one()
            session.add(EquipmentSlot(player_id=player.id, slot='main_hand', item_id=sword.id))
            session.add(SkillSlot(player_id=player.id, slot_type='passive', slot_index=0, skill_id=tough.id))
            await session.commit()

            stats = await to_combat_stats(session, player)
            assert stats.weapon_damage == 5        # sword_t1: damage 5
            assert stats.hp_bonus_percent == 10.0  # toughness: +10% HP
    run_test(scenario)


def test_passive_bonuses_are_read_for_events(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            bully = (await session.execute(select(Skill).where(Skill.key == 'bully'))).scalar_one()
            weak_spot = (await session.execute(select(Skill).where(Skill.key == 'weak_spot'))).scalar_one()
            session.add(SkillSlot(player_id=player.id, slot_type='passive', slot_index=0, skill_id=bully.id))
            session.add(SkillSlot(player_id=player.id, slot_type='passive', slot_index=1, skill_id=weak_spot.id))
            await session.commit()

            stats = await to_combat_stats(session, player)
            assert stats.crit_damage_bonus == 0.25
            assert stats.passives['encounter_bonus_percent'] == 25
        bonuses = await get_player_passive_bonuses(TEST_VK_ID)
        assert bonuses['encounter_bonus_percent'] == 25
        assert bonuses['crit_damage_bonus'] == 0.25
    run_test(scenario)


def test_battle_flow_attack(db_ready, redis_ready):
    async def scenario():
        player, monster = await start_battle_from_event(TEST_VK_ID)
        assert monster is not None
        turn = await do_attack(TEST_VK_ID)
        assert turn.player_hit is not None
    run_test(scenario)


def test_basic_attack_trains_strength(db_ready, redis_ready, monkeypatch):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.accuracy = 100
            await session.commit()
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=500, max_hp=500, damage=0,
            accuracy=0, agility=0, armor=0, luck=0,
        ))
        real_random = random.Random
        monkeypatch.setattr(game_domain.random, 'Random', lambda: real_random(7))

        turn = await do_attack(TEST_VK_ID)

        assert turn.player_hit.hit is True
        async with async_session() as session:
            trained = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            assert trained.strength_progress == 1.0
    run_test(scenario)


def test_award_training_levels_stat_and_keeps_remainder(db_ready, redis_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.strength_progress = 59.5

            leveled = await award_training(session, stored, TEST_VK_ID, 'strength')
            await session.commit()

            assert leveled is True
            assert stored.strength == 6
            assert stored.strength_progress == 0.5
    run_test(scenario)


def test_award_training_respects_floor_and_battle_cap(db_ready, redis_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.max_floor = 10
            stored.current_floor = 7
            await award_training(session, stored, TEST_VK_ID, 'agility')
            assert stored.agility_progress == 0.0

            stored.current_floor = 8
            await award_training(session, stored, TEST_VK_ID, 'agility')
            assert stored.agility_progress == 0.25

            stored.current_floor = 10
            for _ in range(12):
                await award_training(session, stored, TEST_VK_ID, 'strength')
            await session.commit()

            assert stored.agility_progress == 0.25
            assert stored.strength_progress == TRAINING_BATTLE_CAP - 0.25
    run_test(scenario)


def test_stance_requires_weapon_and_applies_bonus(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        status, _ = await stances.set_stance(TEST_VK_ID, 'slashing')
        assert status == StanceStatus.UNAVAILABLE

        async with async_session() as session:
            sword = await _item_by_key(session, 'sword_t1')
            session.add(EquipmentSlot(player_id=player.id, slot='main_hand', item_id=sword.id))
            await session.commit()

        unknown, _ = await stances.set_stance(TEST_VK_ID, 'dance_of_blades')
        assert unknown == StanceStatus.UNKNOWN
        status, changed = await stances.set_stance(TEST_VK_ID, 'slashing')
        assert status == StanceStatus.OK
        assert changed.stance == 'slashing'
        assert set(await stances.get_available_stances(TEST_VK_ID)) == {'slashing', 'fencing'}

        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stats = await to_combat_stats(session, stored)
            assert stats.weapon_damage == 7    # деревянный меч 5 + рубящая стойка 2

        status, _ = await stances.set_stance(TEST_VK_ID, 'fencing')
        assert status == StanceStatus.OK
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stats = await to_combat_stats(session, stored)
            assert stats.accuracy == 7
            assert stats.armor == 2
    run_test(scenario)


def test_noncombat_slot_allows_one_action_and_resets_after_attack(db_ready, redis_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.hp = 20
            potion = (await session.execute(select(Item).where(Item.key == 'potion_hp'))).scalar_one()
            await session.commit()
            potion_id = potion.id
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=500, max_hp=500, damage=0,
            accuracy=0, agility=0, armor=0, luck=0,
        ))

        first = await economy.use_potion(TEST_VK_ID, potion_id)
        assert first.status == PotionStatus.OK
        assert await BattleStateRepository().is_noncombat_used(TEST_VK_ID) is True
        blocked = await economy.use_potion(TEST_VK_ID, potion_id)
        assert blocked.status == PotionStatus.ALREADY_USED

        turn = await do_attack(TEST_VK_ID)
        assert turn.monster is not None and turn.victory is False
        assert await BattleStateRepository().is_noncombat_used(TEST_VK_ID) is False
        again = await economy.use_potion(TEST_VK_ID, potion_id)
        assert again.status == PotionStatus.OK
    run_test(scenario)


def test_failed_flee_does_not_trigger_monster_attack(db_ready, redis_ready, monkeypatch):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=500, max_hp=500, damage=10,
            accuracy=0, agility=0, armor=0, luck=0,
        ))
        monkeypatch.setattr(game_domain, 'try_flee', lambda stats, monster: False)

        turn = await combat.do_flee(TEST_VK_ID)

        assert turn.fled is False
        assert turn.monster_hit is None
        assert turn.player.hp == 45
        assert await BattleStateRepository().is_noncombat_used(TEST_VK_ID) is True
        blocked = await combat.do_flee(TEST_VK_ID)
        assert blocked.noncombat_spent is True
    run_test(scenario)


def test_guard_seal_blocks_one_basic_attack_and_is_spent(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            sword = await _item_by_key(session, 'sword_t1')
            seal = await _item_by_key(session, 'seal_guard')
            session.add(EquipmentSlot(player_id=player.id, slot='main_hand', item_id=sword.id))
            session.add(EquipmentSlot(player_id=player.id, slot='off_hand', item_id=seal.id))
            await session.commit()
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=500, max_hp=500, damage=10,
            accuracy=0, agility=0, armor=0, luck=0,
        ))
        monkeypatch.setattr(
            game_domain, 'monster_attack',
            lambda stats, monster, rng=None: (AttackResult(True, 10, False), max(0, stats.hp - 10)),
        )

        guarded = await combat.use_seal(TEST_VK_ID, 'guard')

        assert guarded.seal_used == 'guard'
        assert guarded.monster_hit is None
        assert guarded.player.hp == 45
        assert await BattleStateRepository().is_noncombat_used(TEST_VK_ID) is True
        assert await BattleStateRepository().is_seal_used(TEST_VK_ID, 'guard') is True
        blocked_again = await combat.use_seal(TEST_VK_ID, 'guard')
        assert blocked_again.noncombat_spent is True

        blocked = await do_attack(TEST_VK_ID)
        assert blocked.monster_hit.blocked is True
        assert blocked.player.hp == 45
        assert await BattleStateRepository().is_noncombat_used(TEST_VK_ID) is False
        spent = await combat.use_seal(TEST_VK_ID, 'guard')
        assert 'исчерпан' in spent.seal_error

        next_turn = await do_attack(TEST_VK_ID)
        assert next_turn.monster_hit.hit is True
        assert next_turn.player.hp == 35
    run_test(scenario)


def test_silence_seal_spends_charge_and_expires_after_enemy_turn(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            sword = await _item_by_key(session, 'sword_t1')
            seal = await _item_by_key(session, 'seal_silence')
            session.add(EquipmentSlot(player_id=player.id, slot='main_hand', item_id=sword.id))
            session.add(EquipmentSlot(player_id=player.id, slot='off_hand', item_id=seal.id))
            await session.commit()
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=500, max_hp=500, damage=10,
            accuracy=0, agility=0, armor=0, luck=0,
        ))
        monkeypatch.setattr(
            game_domain, 'monster_attack',
            lambda stats, monster, rng=None: (AttackResult(True, 10, False), max(0, stats.hp - 10)),
        )

        turn = await combat.use_seal(TEST_VK_ID, 'silence')

        assert turn.seal_used == 'silence'
        assert turn.monster_hit is None
        assert await BattleStateRepository().is_seal_used(TEST_VK_ID, 'silence') is True
        assert await BattleStateRepository().silence_turns(TEST_VK_ID) == 1
        assert turn.player.hp == 45

        answered = await do_attack(TEST_VK_ID)
        assert answered.player.hp == 35
        assert await BattleStateRepository().silence_turns(TEST_VK_ID) == 0
        spent = await combat.use_seal(TEST_VK_ID, 'silence')
        assert 'исчерпан' in spent.seal_error
    run_test(scenario)


def test_monster_active_ability_deals_more_and_goes_on_cooldown(db_ready, redis_ready, monkeypatch):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Каменный страж', hp=500, max_hp=500, damage=10,
            accuracy=0, agility=0, armor=0, luck=0, archetype_key='brute',
        ))
        monkeypatch.setattr(
            game_domain, 'monster_attack',
            lambda stats, monster, rng=None: (AttackResult(True, 10, False), max(0, stats.hp - 10)),
        )

        first = await do_attack(TEST_VK_ID)

        assert first.monster_action_name == 'Обвал'
        assert first.monster_hit.damage == 18
        assert first.player.hp == 27
        assert (await BattleRepository().get(TEST_VK_ID)).ability_cooldown == 3

        second = await do_attack(TEST_VK_ID)
        assert second.monster_action_name == 'Атака'
        assert second.monster_hit.damage == 10
        assert (await BattleRepository().get(TEST_VK_ID)).ability_cooldown == 2
    run_test(scenario)


def test_silence_forces_basic_attack_then_ability_returns(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            sword = await _item_by_key(session, 'sword_t1')
            seal = await _item_by_key(session, 'seal_silence')
            session.add(EquipmentSlot(player_id=player.id, slot='main_hand', item_id=sword.id))
            session.add(EquipmentSlot(player_id=player.id, slot='off_hand', item_id=seal.id))
            await session.commit()
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Каменный страж', hp=500, max_hp=500, damage=10,
            accuracy=0, agility=0, armor=0, luck=0, archetype_key='brute',
        ))
        monkeypatch.setattr(
            game_domain, 'monster_attack',
            lambda stats, monster, rng=None: (AttackResult(True, 10, False), max(0, stats.hp - 10)),
        )

        silenced = await combat.use_seal(TEST_VK_ID, 'silence')
        assert silenced.monster_hit is None
        assert silenced.player.hp == 45
        assert (await BattleRepository().get(TEST_VK_ID)).ability_cooldown == 0

        after = await do_attack(TEST_VK_ID)
        assert after.monster_action_name == 'Атака'
        assert after.player.hp == 35

        again = await do_attack(TEST_VK_ID)
        assert again.monster_action_name == 'Обвал'
        assert again.player.hp == 17
    run_test(scenario)


def test_guard_is_not_spent_on_active_ability(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            sword = await _item_by_key(session, 'sword_t1')
            seal = await _item_by_key(session, 'seal_guard')
            session.add(EquipmentSlot(player_id=player.id, slot='main_hand', item_id=sword.id))
            session.add(EquipmentSlot(player_id=player.id, slot='off_hand', item_id=seal.id))
            await session.commit()
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Каменный страж', hp=500, max_hp=500, damage=10,
            accuracy=0, agility=0, armor=0, luck=0, archetype_key='brute',
        ))
        monkeypatch.setattr(
            game_domain, 'monster_attack',
            lambda stats, monster, rng=None: (AttackResult(True, 10, False), max(0, stats.hp - 10)),
        )

        guarded = await combat.use_seal(TEST_VK_ID, 'guard')
        assert guarded.monster_hit is None
        assert guarded.player.hp == 45

        ability = await do_attack(TEST_VK_ID)
        assert ability.monster_action_name == 'Обвал'
        assert ability.player.hp == 27

        blocked = await do_attack(TEST_VK_ID)
        assert blocked.monster_action_name == 'Атака'
        assert blocked.monster_hit.blocked is True
        assert blocked.player.hp == 27
    run_test(scenario)


def test_battle_flow_mimic_from_chest(db_ready, redis_ready):
    async def scenario():
        player, monster = await start_mimic_battle(TEST_VK_ID)
        assert monster.name == 'Мимик'
        assert monster.archetype_key == 'mimic'
        assert monster.is_guardian is False
        stored = await BattleRepository().get(TEST_VK_ID)
        assert stored is not None and stored.name == 'Мимик'
        turn = await do_attack(TEST_VK_ID)
        assert turn.player_hit is not None
    run_test(scenario)


def test_battle_skill_applies_burn_and_ticks(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.concentration = 100
            fire = (await session.execute(select(Skill).where(Skill.key == 'fireball'))).scalar_one()
            session.add(SkillSlot(player_id=player.id, slot_type='active', slot_index=0, skill_id=fire.id))
            await session.commit()
            fire_id = fire.id
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=500, max_hp=500, damage=0,
            accuracy=0, agility=0, armor=0, luck=0,
        ))

        real_random = random.Random
        monkeypatch.setattr(game_domain.random, 'Random', lambda: real_random(7))
        turn = await use_skill(TEST_VK_ID, fire_id)
        assert turn.player_hit.hit is True
        assert turn.player_hit.damage > 0
        async with async_session() as session:
            trained = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            assert trained.concentration_progress == 1.0
        after_cast = await BattleRepository().get(TEST_VK_ID)
        assert after_cast.burn_turns == 2
        assert after_cast.burn_damage > 0
        assert after_cast.hp == 500 - turn.player_hit.damage

        blocked = await use_skill(TEST_VK_ID, fire_id)
        assert blocked.on_cooldown is True
        assert blocked.cooldown_remaining == 2

        next_turn = await do_attack(TEST_VK_ID)
        assert next_turn.burn_damage == after_cast.burn_damage
        after_tick = await BattleRepository().get(TEST_VK_ID)
        assert after_tick.burn_turns == 1
    run_test(scenario)


def test_rest_ambush_triggers_on_successful_roll(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        assert player.hp == 45    # старт с полным здоровьем
        monkeypatch.setattr(progression, 'roll_rest_ambush', lambda: True)

        status, rested_player, delay = await progression.start_rest(TEST_VK_ID)

        assert status == RestStatus.AMBUSH
        assert delay == 0
        assert rested_player.hp == 45
        assert await progression.is_busy(TEST_VK_ID) is False
        assert await progression.is_battling(TEST_VK_ID) is False
    run_test(scenario)


def test_rest_at_full_hp_is_indefinite_until_cancelled(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        assert player.hp == 45
        monkeypatch.setattr(progression, 'roll_rest_ambush', lambda: False)

        status, rested_player, delay = await progression.start_rest(TEST_VK_ID)

        assert status == RestStatus.RESTING
        assert rested_player.hp == 45
        assert delay is None    # без таймера — пока игрок не прервёт отдых
        assert await progression.is_busy(TEST_VK_ID) is True
    run_test(scenario)


def test_rest_at_partial_hp_heals_and_clears_busy(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.hp = 22
            await session.commit()
        monkeypatch.setattr(progression, 'roll_rest_ambush', lambda: False)

        status, rested_player, delay = await progression.start_rest(TEST_VK_ID)

        assert status == RestStatus.RESTING
        assert rested_player.hp == 22
        assert delay == 10    # 49% HP → 5 + (100−49)//10
        restored = await progression.complete_rest(TEST_VK_ID)
        assert restored.hp == 45
        assert await progression.is_busy(TEST_VK_ID) is False
    run_test(scenario)


def test_quiet_rest_allows_rest_even_at_full_hp(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            quiet = (await session.execute(select(Skill).where(Skill.key == 'quiet_rest'))).scalar_one()
            session.add(SkillSlot(player_id=player.id, slot_type='passive', slot_index=0, skill_id=quiet.id))
            await session.commit()
        monkeypatch.setattr(progression, 'REST_AMBUSH_CHANCE', 1.0)

        status, rested_player, delay = await progression.start_rest(TEST_VK_ID)

        assert status == RestStatus.RESTING
        assert rested_player.hp == 45
        assert delay is None    # полное HP: бессрочный безопасный отдых
        assert await progression.is_busy(TEST_VK_ID) is True
    run_test(scenario)


class FakeVkMessage:
    def __init__(self, text='Исследовать'):
        self.from_id = TEST_VK_ID
        self.text = text
        self.answers = []

    async def answer(self, text, keyboard=None, attachment=None, **kwargs):
        self.answers.append((text, keyboard, attachment))


def test_guardian_victory_offers_ascent_on_next_research(db_ready, redis_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            floor_before = stored.current_floor
            guardian = Combatant(
                name='Хранитель', hp=0, max_hp=1, damage=0, accuracy=0,
                agility=0, armor=0, is_guardian=True, archetype_key='guardian',
            )
            turn = await _victory(session, TEST_VK_ID, stored, guardian, AttackResult(True, 1, False))
            assert turn.victory is True
            assert stored.max_floor == floor_before + 1

        assert await progression.is_ascent_offered(TEST_VK_ID) is True

        message = FakeVkMessage('Исследовать')
        await movement_handlers.research_handler(message)
        text, keyboard, attachment = message.answers[0]
        assert 'Подняться' in text
        assert keyboard == movement_handlers.ascent_offer_keyboard()
        assert attachment == art_attachment('tower_up')

        moved, player = await progression.move_up(TEST_VK_ID)
        assert moved is True
        assert player.current_floor == floor_before + 1
        assert await progression.is_ascent_offered(TEST_VK_ID) is False
    run_test(scenario)


def test_rest_ambush_never_generates_guardian(db_ready, redis_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        for _ in range(20):
            await GuardianRepository().increment(TEST_VK_ID)

        player, monster = await start_rest_ambush(TEST_VK_ID)

        assert monster.is_guardian is False
        assert monster.archetype_key in {'brute', 'runner', 'shooter'}
        assert await progression.is_battling(TEST_VK_ID) is True
    run_test(scenario)


def test_cultivation_purchase_requires_level_gold_cores_and_reputation(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        view = await pavilion.get_cultivation_view(TEST_VK_ID)
        assert len(view.offers) == 5
        assert {offer.key for offer in view.offers} == set(CULTIVATION_PRICES)
        assert all(offer.locked for offer in view.offers)
        by_key = {offer.key: offer for offer in view.offers}
        for key, expected in {
            'cult_heavenly_blade': (15000, 1000, 5000),
            'cult_wind_shadow': (15000, 1000, 5000),
            'cult_immovable_rock': (15000, 1000, 5000),
            'cult_heart_flame': (18000, 1200, 6000),
            'cult_qi_circulation': (20000, 1500, 7000),
        }.items():
            offer = by_key[key]
            assert (offer.gold_price, offer.core_price, offer.reputation_price) == expected
        offer = by_key['cult_heavenly_blade']
        assert view.cores == 0

        async def set_player(**values):
            async with async_session() as session:
                stored = (await session.execute(
                    select(Player).where(Player.vk_id == TEST_VK_ID)
                )).scalar_one()
                for name, value in values.items():
                    setattr(stored, name, value)
                await session.commit()

        async def set_cores(quantity):
            async with async_session() as session:
                core = await _item_by_key(session, 'beast_core')
                row = (await session.execute(
                    select(InventoryItem).where(
                        InventoryItem.player_id == player.id,
                        InventoryItem.item_id == core.id,
                    )
                )).scalars().first()
                if row is None:
                    session.add(InventoryItem(player_id=player.id, item_id=core.id, quantity=quantity))
                else:
                    row.quantity = quantity
                await session.commit()

        await set_player(max_floor=9, gold=20_000, reputation=6_000)
        await set_cores(1000)
        result = await pavilion.buy_cultivation_technique(TEST_VK_ID, offer.item_id)
        assert result.status == PavilionStatus.LEVEL_TOO_LOW
        assert result.required_level == CULTIVATION_LEVEL_REQUIRED == 10
        assert 'cult_heavenly_blade' not in await _inventory(player.id)

        await set_player(max_floor=10, gold=14_999)
        result = await pavilion.buy_cultivation_technique(TEST_VK_ID, offer.item_id)
        assert result.status == PavilionStatus.NOT_ENOUGH_GOLD
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.reputation) == (14_999, 6_000)
        assert await get_beast_core_count(TEST_VK_ID) == 1000

        await set_player(gold=15_000)
        await set_cores(999)
        result = await pavilion.buy_cultivation_technique(TEST_VK_ID, offer.item_id)
        assert result.status == PavilionStatus.NOT_ENOUGH_CORES
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.reputation) == (15_000, 6_000)
        assert await get_beast_core_count(TEST_VK_ID) == 999
        assert 'cult_heavenly_blade' not in await _inventory(player.id)

        await set_cores(1000)
        await set_player(reputation=4_999)
        result = await pavilion.buy_cultivation_technique(TEST_VK_ID, offer.item_id)
        assert result.status == PavilionStatus.NOT_ENOUGH_REPUTATION
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.reputation) == (15_000, 4_999)
        assert await get_beast_core_count(TEST_VK_ID) == 1000
        assert 'cult_heavenly_blade' not in await _inventory(player.id)

        await set_player(reputation=5000)
        result = await pavilion.buy_cultivation_technique(TEST_VK_ID, offer.item_id)
        assert result.status == PavilionStatus.OK
        assert (result.gold_price, result.core_price, result.reputation_price) == (15000, 1000, 5000)
        assert result.remaining_cores == 0
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.reputation) == (0, 0)
        assert await get_beast_core_count(TEST_VK_ID) == 0
        assert (await _inventory(player.id)).get('cult_heavenly_blade') == 1
    run_test(scenario)


def test_cultivation_training_uses_growth_multipliers(db_ready, redis_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.max_floor = 10
            stored.current_floor = 10
            stored.strength_progress = 59.0
            item = await _item_by_key(session, 'cult_heavenly_blade')
            session.add(EquipmentSlot(player_id=player.id, slot='cultivation_technique', item_id=item.id))
            await session.commit()
            leveled = await award_training(session, stored, TEST_VK_ID, 'strength')
            assert leveled is True
            assert stored.strength == 6
            assert stored.strength_progress == 0.25
            await award_training(session, stored, TEST_VK_ID, 'concentration')
            assert stored.concentration_progress == 0.80
            await session.commit()
    run_test(scenario)


def test_cultivation_modifiers_apply_through_combat_stats(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            body = await _item_by_key(session, 'body_t1')
            item = await _item_by_key(session, 'cult_heavenly_blade')
            session.add(EquipmentSlot(player_id=player.id, slot='body', item_id=body.id))
            session.add(EquipmentSlot(player_id=player.id, slot='cultivation_technique', item_id=item.id))
            await session.commit()
            stats = await to_combat_stats(session, stored)
            assert stats.accuracy == stored.accuracy - 2
            assert stats.penetration == 2
            assert abs(stats.armor - 2.55) < 1e-9
            assert stats.passives['physical_damage_percent'] == 15
            assert stats.passives['armor_percent'] == -15
            assert 'growth' not in stats.passives
    run_test(scenario)


def test_cultivation_heart_flame_extends_burn_and_qi_shortens_cooldown(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.concentration = 100
            fire = (await session.execute(select(Skill).where(Skill.key == 'fireball'))).scalar_one()
            session.add(SkillSlot(player_id=player.id, slot_type='active', slot_index=0, skill_id=fire.id))
            item = await _item_by_key(session, 'cult_heart_flame')
            session.add(EquipmentSlot(player_id=player.id, slot='cultivation_technique', item_id=item.id))
            await session.commit()
            fire_id = fire.id
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=2000, max_hp=2000, damage=0,
            accuracy=0, agility=0, armor=0, luck=0,
        ))
        real_random = random.Random
        monkeypatch.setattr(game_domain.random, 'Random', lambda: real_random(7))
        turn = await use_skill(TEST_VK_ID, fire_id)
        assert turn.player_hit.hit is True
        assert turn.player_hit.damage > 0
        after_cast = await BattleRepository().get(TEST_VK_ID)
        assert after_cast.burn_turns == 3

        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            qi = await _item_by_key(session, 'cult_qi_circulation')
            row = (await session.execute(
                select(EquipmentSlot).where(
                    EquipmentSlot.player_id == player.id,
                    EquipmentSlot.slot == 'cultivation_technique',
                )
            )).scalar_one()
            row.item_id = qi.id
            await session.commit()
        await SkillCooldownRepository().clear(TEST_VK_ID)
        turn = await use_skill(TEST_VK_ID, fire_id)
        assert turn.player_hit.hit is True
        cooldowns = await SkillCooldownRepository().get(TEST_VK_ID)
        assert cooldowns[str(fire_id)] == 2
    run_test(scenario)


def test_tavern_simple_meal_restores_satiety_and_hp(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.satiety = 30
            stored.hp = 5
            stored.gold = 100
            await session.commit()
        result = await economy.eat_food(TEST_VK_ID, 'simple_meal')
        assert result.status == EatStatus.OK
        assert result.meal.name == 'Простое блюдо'
        assert result.healed == 40
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.satiety, fresh.hp) == (80, 100, 45)
        assert fresh.food_buff_stat is None
        assert fresh.food_cooldown_until is None

        # Сытый игрок не может заказать простое блюдо даже ради лечения.
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.hp = 10
            stored.gold = 100
            await session.commit()
        result = await economy.eat_food(TEST_VK_ID, 'simple_meal')
        assert result.status == EatStatus.FULL
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.hp) == (100, 10)

        # При голоде и нехватке золота блюдо не выдаётся и не списывает остаток.
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.satiety = 50
            stored.gold = 19
            await session.commit()
        result = await economy.eat_food(TEST_VK_ID, 'simple_meal')
        assert result.status == EatStatus.NO_GOLD
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.satiety, fresh.hp) == (19, 50, 10)
    run_test(scenario)


def test_special_meal_buff_global_cooldown_and_ordinary_food_allowed(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 1000
            stored.satiety = 0
            stored.hp = 1
            await session.commit()

        result = await economy.eat_food(TEST_VK_ID, 'bull_heart')
        assert result.status == EatStatus.OK
        assert result.meal.name == 'Бычье сердце с гарниром'
        assert result.healed == 44
        assert result.buff is not None
        assert (result.buff.stat, result.buff.stat_label, result.buff.bonus) == ('strength', 'Сила', 3)
        assert 5390 <= result.buff.remaining_seconds <= 5400
        assert 5390 <= result.cooldown_seconds <= 5400
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.satiety, fresh.hp) == (700, 100, 45)
        assert fresh.food_buff_stat == 'strength'
        assert fresh.food_buff_until is not None
        assert fresh.food_cooldown_until is not None
        first_buff_until = fresh.food_buff_until
        first_cooldown_until = fresh.food_cooldown_until

        view = await economy.get_tavern_view(TEST_VK_ID)
        assert view.active_buff is not None
        assert view.active_buff.name == 'Бычье сердце с гарниром'
        assert view.cooldown_seconds > 5300
        assert view.max_hp == 45

        result = await economy.eat_food(TEST_VK_ID, 'quail_pot')
        assert result.status == EatStatus.COOLDOWN
        fresh = await get_or_create_player(TEST_VK_ID)
        assert fresh.gold == 700

        # Простое блюдо не входит в общий кулдаун и не снимает активный бафф.
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.satiety = 30
            stored.hp = 10
            await session.commit()
        result = await economy.eat_food(TEST_VK_ID, 'simple_meal')
        assert result.status == EatStatus.OK
        assert result.healed == 35
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.hp, fresh.satiety) == (680, 45, 100)
        assert fresh.food_buff_stat == 'strength'
        assert fresh.food_buff_until == first_buff_until
        assert fresh.food_cooldown_until == first_cooldown_until

        # Особое блюдо можно заказать при полной сытости, когда КД уже прошёл.
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 400
            stored.hp = 1
            stored.satiety = 100
            stored.food_buff_stat = None
            stored.food_buff_until = None
            stored.food_cooldown_until = utc_now() - timedelta(seconds=1)
            await session.commit()
        result = await economy.eat_food(TEST_VK_ID, 'fried_tofu')
        assert result.status == EatStatus.OK
        assert result.cooldown_seconds > 5300
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.hp, fresh.satiety) == (100, 45, 100)
        assert fresh.food_buff_stat == 'concentration'
    run_test(scenario)


def test_each_special_food_buffs_its_stat_and_heals_to_full(db_ready, redis_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        specials = ('bull_heart', 'quail_pot', 'bear_liver', 'fried_tofu')
        for key in specials:
            async with async_session() as session:
                stored = (await session.execute(
                    select(Player).where(Player.vk_id == TEST_VK_ID)
                )).scalar_one()
                stored.gold = 1000
                stored.satiety = 100
                stored.hp = 1
                stored.food_buff_stat = None
                stored.food_buff_until = None
                stored.food_cooldown_until = None
                await session.commit()

            result = await economy.eat_food(TEST_VK_ID, key)
            assert result.status == EatStatus.OK
            offer = FOOD_BY_KEY[key]
            async with async_session() as session:
                stored = (await session.execute(
                    select(Player).where(Player.vk_id == TEST_VK_ID)
                )).scalar_one()
                stats = await to_combat_stats(session, stored)
                for stat in ('strength', 'agility', 'endurance', 'concentration'):
                    expected = getattr(stored, stat) + (3 if stat == offer.stat else 0)
                    assert getattr(stats, stat) == expected
                assert getattr(stored, offer.stat) == 5
                expected_hp = 60 if offer.stat == 'endurance' else 45
                assert stored.hp == expected_hp
                assert await max_hp_for(session, stored) == expected_hp
    run_test(scenario)


def test_food_buff_expiry_and_death_clear_buff_but_keep_cooldown(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 1000
            stored.satiety = 0
            stored.hp = 5
            await session.commit()
        result = await economy.eat_food(TEST_VK_ID, 'bear_liver')
        assert result.status == EatStatus.OK
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.hp, fresh.endurance) == (60, 5)

        # Бафф закончился по времени: Выносливость и максимум HP снова базовые.
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.food_buff_until = utc_now() - timedelta(seconds=1)
            await session.commit()
        fresh = await get_or_create_player(TEST_VK_ID)
        assert active_food_buff(fresh) is None
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stats = await to_combat_stats(session, stored)
            assert stats.endurance == stored.endurance == 5
            assert await max_hp_for(session, stored) == 45
        result = await economy.eat_food(TEST_VK_ID, 'quail_pot')
        assert result.status == EatStatus.COOLDOWN

        # Освобождаем КД, едим особое блюдо и умираем: бафф исчезает, КД остаётся.
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.food_cooldown_until = None
            stored.food_buff_stat = None
            stored.food_buff_until = None
            await session.commit()
        result = await economy.eat_food(TEST_VK_ID, 'bull_heart')
        assert result.status == EatStatus.OK
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            cooldown_before_death = stored.food_cooldown_until
            assert cooldown_before_death is not None
            apply_death_penalty(stored)
            await session.commit()
            assert stored.food_buff_stat is None
            assert stored.food_buff_until is None
            assert stored.food_cooldown_until == cooldown_before_death
        view = await economy.get_tavern_view(TEST_VK_ID)
        assert view.active_buff is None
        assert view.cooldown_seconds > 5300
        result = await economy.eat_food(TEST_VK_ID, 'fried_tofu')
        assert result.status == EatStatus.COOLDOWN
    run_test(scenario)


def test_ring_upgrade_purchase_increases_capacity_and_doubles_price(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 4999
            stored.ring_upgrades = 0
            await session.commit()

        result = await economy.buy_ring_upgrade(TEST_VK_ID)
        assert result.status == RingUpgradeStatus.NO_GOLD
        assert (result.price, result.old_capacity, result.new_capacity) == (5000, 10, 10)
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.ring_upgrades, ring_capacity(fresh)) == (4999, 0, 10)

        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 15000
            await session.commit()

        result = await economy.buy_ring_upgrade(TEST_VK_ID)
        assert result.status == RingUpgradeStatus.OK
        assert (result.price, result.old_capacity, result.new_capacity) == (5000, 10, 16)
        assert result.player.gold == 10000
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.ring_upgrades, ring_capacity(fresh)) == (1, 16)

        result = await economy.buy_ring_upgrade(TEST_VK_ID)
        assert result.status == RingUpgradeStatus.OK
        assert (result.price, result.old_capacity, result.new_capacity) == (10000, 16, 22)
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.ring_upgrades, ring_capacity(fresh)) == (0, 2, 22)

        result = await economy.buy_ring_upgrade(TEST_VK_ID)
        assert result.status == RingUpgradeStatus.NO_GOLD
        assert (result.price, result.old_capacity, result.new_capacity) == (20000, 22, 22)
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.gold, fresh.ring_upgrades, ring_capacity(fresh)) == (0, 2, 22)
    run_test(scenario)


def test_ring_upgrades_raise_actual_item_capacity(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.ring_upgrades = 1
            await session.commit()

        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            assert ring_capacity(stored) == 16
            existing = (await session.execute(
                select(InventoryItem.item_id).where(InventoryItem.player_id == player.id)
            )).scalars().all()
            candidates = (await session.execute(
                select(Item).where(
                    Item.id.not_in(existing),
                    Item.stackable.is_(False),
                ).order_by(Item.id)
            )).scalars().all()
            while await inventory_cells_used(session, player.id) < 16:
                item = candidates.pop(0)
                assert await add_item_to_inventory(session, player.id, item) is True
            assert await inventory_cells_used(session, player.id) == 16
            blocker = candidates.pop(0)
            assert await add_item_to_inventory(session, player.id, blocker) is False
            await session.commit()

        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.ring_upgrades = 2
            await session.commit()
        async with async_session() as session:
            assert await add_item_to_inventory(session, player.id, blocker) is True
            assert await inventory_cells_used(session, player.id) == 17
            await session.commit()
    run_test(scenario)


def test_second_active_skill_slot_costs_25k_and_is_bought_once(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 24_999
            await session.commit()

        result = await economy.buy_active_skill_slot(TEST_VK_ID)
        assert result.status == SkillSlotStatus.NOT_ENOUGH_GOLD
        assert (result.price, result.new_slot_index) == (25_000, None)
        fresh = await get_or_create_player(TEST_VK_ID)
        assert fresh.gold == 24_999

        async with async_session() as session:
            active = (await session.execute(
                select(SkillSlot).where(
                    SkillSlot.player_id == player.id,
                    SkillSlot.slot_type == 'active',
                ).order_by(SkillSlot.slot_index)
            )).scalars().all()
            passive = (await session.execute(
                select(SkillSlot).where(
                    SkillSlot.player_id == player.id,
                    SkillSlot.slot_type == 'passive',
                ).order_by(SkillSlot.slot_index)
            )).scalars().all()
            assert [slot.slot_index for slot in active] == [0]
            assert [slot.slot_index for slot in passive] == [0, 1]

            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 25_000
            await session.commit()

        result = await economy.buy_active_skill_slot(TEST_VK_ID)
        assert result.status == SkillSlotStatus.OK
        assert (result.price, result.new_slot_index) == (25_000, 1)
        assert result.player.gold == 0
        async with async_session() as session:
            active = (await session.execute(
                select(SkillSlot).where(
                    SkillSlot.player_id == player.id,
                    SkillSlot.slot_type == 'active',
                ).order_by(SkillSlot.slot_index)
            )).scalars().all()
            assert [slot.slot_index for slot in active] == [0, 1]
            assert all(slot.skill_id is None for slot in active)
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 30_000
            await session.commit()

        result = await economy.buy_active_skill_slot(TEST_VK_ID)
        assert result.status == SkillSlotStatus.ACTIVE_SLOT_ALREADY_OPEN
        assert result.price == 25_000
        fresh = await get_or_create_player(TEST_VK_ID)
        assert fresh.gold == 30_000
        async with async_session() as session:
            rows = (await session.execute(
                select(SkillSlot).where(
                    SkillSlot.player_id == player.id,
                    SkillSlot.slot_type == 'active',
                )
            )).scalars().all()
            assert len(rows) == 2
    run_test(scenario)


def test_passive_skill_slots_cost_25k_and_double_without_limit(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 175_000
            await session.commit()

        for expected_price, expected_index, expected_gold in [
            (25_000, 2, 150_000),
            (50_000, 3, 100_000),
            (100_000, 4, 0),
        ]:
            result = await economy.buy_passive_skill_slot(TEST_VK_ID)
            assert result.status == SkillSlotStatus.OK
            assert (result.price, result.new_slot_index) == (expected_price, expected_index)
            assert result.player.gold == expected_gold

        async with async_session() as session:
            passive = (await session.execute(
                select(SkillSlot).where(
                    SkillSlot.player_id == player.id,
                    SkillSlot.slot_type == 'passive',
                ).order_by(SkillSlot.slot_index)
            )).scalars().all()
            assert [slot.slot_index for slot in passive] == [0, 1, 2, 3, 4]
            assert all(slot.skill_id is None for slot in passive)

        result = await economy.buy_passive_skill_slot(TEST_VK_ID)
        assert result.status == SkillSlotStatus.NOT_ENOUGH_GOLD
        assert result.price == next_passive_slot_price(5) == 200_000
        fresh = await get_or_create_player(TEST_VK_ID)
        assert fresh.gold == 0
        async with async_session() as session:
            assert (await economy.get_guild_view(TEST_VK_ID)).active_slots == 1
            assert (await economy.get_guild_view(TEST_VK_ID)).passive_slots == 5
            assert (await economy.get_guild_view(TEST_VK_ID)).next_passive_slot_price == 200_000
    run_test(scenario)


def test_concentration_potion_costs_reputation_and_gold_with_scaling_prices(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.reputation = 50
            stored.gold = 499
            stored.concentration = 5
            stored.concentration_purchases = 0
            await session.commit()

        result = await economy.buy_stat(TEST_VK_ID, 'concentration')
        assert result.status == BuyStatus.NO_GOLD
        assert (result.reputation_price, result.gold_price) == (50, 500)
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.concentration, fresh.concentration_purchases, fresh.reputation, fresh.gold) == (5, 0, 50, 499)

        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 500
            await session.commit()
        result = await economy.buy_stat(TEST_VK_ID, 'concentration')
        assert result.status == BuyStatus.OK
        player = result.player
        assert (player.concentration, player.concentration_purchases, player.reputation, player.gold) == (6, 1, 0, 0)

        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.reputation = 99
            stored.gold = 1000
            await session.commit()
        result = await economy.buy_stat(TEST_VK_ID, 'concentration')
        assert result.status == BuyStatus.NO_REPUTATION
        assert (result.reputation_price, result.gold_price) == (100, 1000)
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.concentration, fresh.concentration_purchases, fresh.reputation, fresh.gold) == (6, 1, 99, 1000)

        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.reputation = 150
            await session.commit()
        result = await economy.buy_stat(TEST_VK_ID, 'concentration')
        assert result.status == BuyStatus.OK
        fresh = await get_or_create_player(TEST_VK_ID)
        assert (fresh.concentration, fresh.concentration_purchases, fresh.reputation, fresh.gold) == (7, 2, 50, 0)
    run_test(scenario)


def test_ash_burst_detonates_burning_but_not_on_a_miss(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.concentration = 100
            skill = (await session.execute(select(Skill).where(Skill.key == 'ash_burst'))).scalar_one()
            assert skill.effects['power_mult'] == 2.0
            assert skill.effects['burn_bonus_percent'] == 40
            assert skill.effects['consume_burn'] is True
            session.add(SkillSlot(player_id=player.id, slot_type='active', slot_index=0, skill_id=skill.id))
            await session.commit()
            skill_id = skill.id
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=5000, max_hp=5000, damage=0,
            accuracy=0, agility=0, armor=0, luck=0, burn_turns=2, burn_damage=100,
        ))
        real_random = random.Random
        monkeypatch.setattr(game_domain.random, 'Random', lambda: real_random(7))
        turn = await use_skill(TEST_VK_ID, skill_id)
        assert turn.player_hit.hit is True
        after_cast = await BattleRepository().get(TEST_VK_ID)
        assert after_cast.hp == 5000 - turn.player_hit.damage
        assert after_cast.burn_turns == 0
        assert after_cast.burn_damage == 0
        assert turn.burn_damage == 0

        # Промах не детонирует горение: срабатывает только обычный тик.
        await SkillCooldownRepository().clear(TEST_VK_ID)
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=5000, max_hp=5000, damage=0,
            accuracy=0, agility=0, armor=0, luck=0, burn_turns=2, burn_damage=100,
        ))
        always_miss = SimpleNamespace(random=lambda: 0.999, uniform=lambda low, high: high)
        monkeypatch.setattr(game_domain.random, 'Random', lambda: always_miss)
        missed = await use_skill(TEST_VK_ID, skill_id)
        assert missed.player_hit.hit is False
        after_miss = await BattleRepository().get(TEST_VK_ID)
        assert after_miss.burn_turns == 1
        assert after_miss.burn_damage == 100
    run_test(scenario)


def test_flame_fan_applies_two_ticks_of_twenty_percent_and_has_two_turn_cooldown(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.concentration = 100
            skill = (await session.execute(select(Skill).where(Skill.key == 'flame_fan'))).scalar_one()
            assert skill.effects['power_mult'] == 1.0
            assert skill.effects['burn_percent'] == 18
            assert skill.effects['burn_turns'] == 2
            session.add(SkillSlot(player_id=player.id, slot_type='active', slot_index=0, skill_id=skill.id))
            await session.commit()
            skill_id = skill.id
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=5000, max_hp=5000, damage=0,
            accuracy=0, agility=0, armor=0, luck=0,
        ))
        real_random = random.Random
        monkeypatch.setattr(game_domain.random, 'Random', lambda: real_random(7))
        turn = await use_skill(TEST_VK_ID, skill_id)
        assert turn.player_hit.hit is True
        after_cast = await BattleRepository().get(TEST_VK_ID)
        assert after_cast.burn_turns == 2
        assert after_cast.burn_damage == max(1, round(turn.player_hit.damage * 18 / 100))
        assert turn.burn_damage == 0
        cds = await SkillCooldownRepository().get(TEST_VK_ID)
        assert cds[str(skill_id)] == 2
    run_test(scenario)


def test_moderator_grant_item_quantity_validation():
    assert GrantItemIn(item_key='potion_hp').quantity == 1
    assert GrantItemIn(item_key='potion_hp', quantity=9999).quantity == 9999
    for invalid in (0, -1, 10000):
        with pytest.raises(ValidationError):
            GrantItemIn(item_key='potion_hp', quantity=invalid)


def test_moderator_grant_item_respects_requested_quantity(db_ready, redis_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        result = await grant_item(TEST_VK_ID, GrantItemIn(item_key='herb_moonflower', quantity=5))
        assert result == {'status': 'ok', 'item': 'herb_moonflower', 'quantity': 5}
        async with async_session() as session:
            rows = (await session.execute(
                select(InventoryItem, Item)
                .join(Item, InventoryItem.item_id == Item.id)
                .where(InventoryItem.player_id == player.id, Item.key == 'herb_moonflower')
            )).all()
            assert [(item.key, inv.quantity) for inv, item in rows] == [('herb_moonflower', 5)]

        result = await grant_item(TEST_VK_ID, GrantItemIn(item_key='dagger_t1', quantity=2))
        assert result == {'status': 'ok', 'item': 'dagger_t1', 'quantity': 2}
        async with async_session() as session:
            rows = (await session.execute(
                select(InventoryItem, Item)
                .join(Item, InventoryItem.item_id == Item.id)
                .where(InventoryItem.player_id == player.id, Item.key == 'dagger_t1')
            )).all()
            assert len(rows) == 2
            assert sorted(inv.quantity for inv, _ in rows) == [1, 1]
    run_test(scenario)


def test_victory_grants_scaled_beast_cores_and_reports_loot(
    db_ready, redis_ready, monkeypatch,
):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        monkeypatch.setattr(game_domain, 'roll_loot', lambda *args, **kwargs: None)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            monster = Combatant(
                name='Тренировочная цель', hp=0, max_hp=1, damage=0,
                accuracy=0, agility=0, armor=0, archetype_key='brute',
            )
            turn = None
            for floor, expected_gain in ((1, 1), (9, 1), (10, 2), (19, 2), (20, 3)):
                stored.current_floor = floor
                before = await get_beast_core_count(TEST_VK_ID)
                turn = await _victory(
                    session, TEST_VK_ID, stored, monster, AttackResult(True, 1, False),
                )
                after = await get_beast_core_count(TEST_VK_ID)
                assert after - before == expected_gain
                assert game_domain.beast_core_reward(stored.current_floor) == expected_gain
                if expected_gain == 1:
                    assert turn.loot_name == 'Ядро зверя'
                else:
                    assert turn.loot_name == f'Ядро зверя ×{expected_gain}'

        from app.adapters.vkbot.handlers.common import send_turn_result
        message = FakeVkMessage()
        await send_turn_result(message, turn, '⚔️ Победа')
        assert '🎁 Добыча: Ядро зверя ×3.' in message.answers[0][0]
    run_test(scenario)


def test_earth_cover_reduces_two_enemy_hits_then_expires(db_ready, redis_ready, monkeypatch):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.endurance = 100
            stored.hp = 500
            skill = (await session.execute(select(Skill).where(Skill.key == 'earth_cover'))).scalar_one()
            assert skill.effects == {'ward_percent': 40, 'ward_turns': 2, 'cooldown': 4}
            session.add(SkillSlot(player_id=player.id, slot_type='active', slot_index=0, skill_id=skill.id))
            await session.commit()
            skill_id = skill.id
        await BattleRepository().save(TEST_VK_ID, Combatant(
            name='Тренировочная цель', hp=5000, max_hp=5000, damage=0,
            accuracy=0, agility=0, armor=0, luck=0,
        ))

        def fixed_hit(stats, monster, rng=None):
            return AttackResult(True, 100, False), max(0, stats.hp - 100)

        monkeypatch.setattr(game_domain, 'monster_attack', fixed_hit)
        opened = await use_skill(TEST_VK_ID, skill_id)
        assert opened.player_hit.hit is False
        assert opened.monster.hp == 5000
        assert opened.monster_hit.damage == 60
        assert opened.player.hp == 440
        state = BattleStateRepository()
        assert await state.ward_damage_reduction(TEST_VK_ID) == 40

        second_hit = await do_attack(TEST_VK_ID)
        assert second_hit.monster_hit.damage == 60
        assert second_hit.player.hp == 380
        assert await state.ward_damage_reduction(TEST_VK_ID) == 0

        third_hit = await do_attack(TEST_VK_ID)
        assert third_hit.monster_hit.damage == 100
        assert third_hit.player.hp == 280
    run_test(scenario)
