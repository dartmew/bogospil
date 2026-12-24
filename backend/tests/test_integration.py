import asyncio
import random

from sqlalchemy import select

from app.application.alchemy import smelt_beast_cores
from app.application.combat import do_attack, start_battle_from_event, start_mimic_battle
from app.application.combat_stats import to_combat_stats
from app.application.inventory import add_item_to_inventory, remove_item_from_inventory
from app.application.players import get_or_create_player
from app.infrastructure.battle_potion_repository import BattlePotionRepository
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.db import async_session, engine
from app.infrastructure.guardian_repository import GuardianRepository
from app.infrastructure.models import EquipmentSlot, InventoryItem, Item, Player, Skill, SkillSlot
from app.infrastructure.redis import redis_client
from app.infrastructure.skill_cooldown_repository import SkillCooldownRepository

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

        failed = await smelt_beast_cores(TEST_VK_ID, rng=random.Random(0))   # 0.844 → провал
        assert failed.success is False
        assert failed.returned == 40
        assert failed.remaining_cores == 90

        ok = await smelt_beast_cores(TEST_VK_ID, rng=random.Random(1))       # 0.134 → успех
        assert ok.success is True
        assert ok.gained == 1
        assert ok.remaining_cores == 40
        inv = await _inventory(player.id)
        assert inv.get('heavenly_core', 0) >= 1
    run_test(scenario)


def test_combat_stats_equipment_and_passive(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            sword = await _item_by_key(session, 'sword_t1')
            tough = (await session.execute(select(Skill).where(Skill.key == 'toughness'))).scalar_one()
            session.add(EquipmentSlot(player_id=player.id, slot='weapon', item_id=sword.id))
            session.add(SkillSlot(player_id=player.id, slot_type='passive', slot_index=0, skill_id=tough.id))
            await session.commit()

            stats = await to_combat_stats(session, player)
            assert stats.weapon_damage == 5        # sword_t1: damage 5
            assert stats.hp_bonus_percent == 10.0  # toughness: +10% HP
    run_test(scenario)


def test_battle_flow_attack(db_ready, redis_ready):
    async def scenario():
        player, monster = await start_battle_from_event(TEST_VK_ID)
        assert monster is not None
        turn = await do_attack(TEST_VK_ID)
        assert turn.player_hit is not None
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
