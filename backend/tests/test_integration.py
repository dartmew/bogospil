import asyncio
import random

from sqlalchemy import select

from app.application import pavilion, progression, shop
from app.application.alchemy import get_beast_core_count, smelt_beast_cores
from app.application.combat import (
    _victory, do_attack, start_battle_from_event, start_mimic_battle, start_rest_ambush, use_skill,
)
from app.application.combat_stats import get_player_passive_bonuses, to_combat_stats
from app.application.inventory import (
    INVENTORY_CAPACITY, add_item_to_inventory, remove_item_from_inventory,
)
from app.application.players import get_or_create_player
from app.application.statuses import PavilionStatus, RestStatus, ShopStatus
from app.adapters.vkbot.art import art_attachment
from app.adapters.vkbot.handlers import movement as movement_handlers
from app.domain import game as game_domain
from app.domain.engine import AttackResult, Combatant
from app.infrastructure.ascent_repository import AscentRepository
from app.infrastructure.battle_potion_repository import BattlePotionRepository
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.action_repository import ActionRepository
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
    await ActionRepository().clear(TEST_VK_ID)
    await AscentRepository().clear(TEST_VK_ID)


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
        assert offers[0].price == 15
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
            stored.gold = 100
            await session.commit()
        potion_id = await _item_id('potion_hp')

        result = await shop.buy_item(TEST_VK_ID, potion_id)

        assert result.status == ShopStatus.OK
        assert result.price == 15
        assert result.player.gold == 85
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
        assert len(view.offers) == 15
        assert {offer.category for offer in view.offers} == set(pavilion.TECHNIQUE_CATEGORIES)
        assert len([o for o in view.offers if o.category == 'general']) == 6
        mage = await pavilion.get_pavilion_view(TEST_VK_ID, 'mage')
        assert {offer.key for offer in mage.offers} == {'fireball', 'living_fire', 'smoke_trail'}
        assert all(offer.gold_price > 0 and offer.core_price > 0 for offer in view.offers)
        assert next(offer for offer in view.offers if offer.key == 'power_strike').owned == 1
    run_test(scenario)


def test_pavilion_buy_technique_for_gold(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 250
            await session.commit()
        offers = (await pavilion.get_pavilion_view(TEST_VK_ID, 'mage')).offers
        offer = next(offer for offer in offers if offer.key == 'fireball')

        result = await pavilion.buy_technique(TEST_VK_ID, offer.item_id, 'gold')

        assert result.status == PavilionStatus.OK
        assert result.price == 220
        assert result.player.gold == 30
        assert (await _inventory(player.id))['book_fireball'] == 1

        again = await pavilion.buy_technique(TEST_VK_ID, offer.item_id, 'gold')
        assert again.status == PavilionStatus.NOT_ENOUGH_GOLD
        assert again.player.gold == 30
        assert (await _inventory(player.id))['book_fireball'] == 1
    run_test(scenario)


def test_pavilion_buy_technique_for_beast_cores(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            core = await _item_by_key(session, 'beast_core')
            session.add(InventoryItem(player_id=player.id, item_id=core.id, quantity=30))
            await session.commit()
        offers = (await pavilion.get_pavilion_view(TEST_VK_ID, 'rogue')).offers
        offer = next(offer for offer in offers if offer.key == 'quick_stab')

        result = await pavilion.buy_technique(TEST_VK_ID, offer.item_id, 'cores')

        assert result.status == PavilionStatus.OK
        assert result.price == 25
        assert result.remaining_cores == 5
        assert await get_beast_core_count(TEST_VK_ID) == 5
        assert (await _inventory(player.id))['book_quick_stab'] == 1

        again = await pavilion.buy_technique(TEST_VK_ID, offer.item_id, 'cores')
        assert again.status == PavilionStatus.NOT_ENOUGH_CORES
        assert await get_beast_core_count(TEST_VK_ID) == 5
    run_test(scenario)


def test_pavilion_full_backpack_does_not_charge(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 500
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
            session.add(InventoryItem(player_id=player.id, item_id=core.id, quantity=100))
            await session.commit()
        offers = (await pavilion.get_pavilion_view(TEST_VK_ID)).offers
        offer = next(offer for offer in offers if offer.key == 'fireball')

        for currency in ('gold', 'cores'):
            result = await pavilion.buy_technique(TEST_VK_ID, offer.item_id, currency)
            assert result.status == PavilionStatus.INVENTORY_FULL
        assert (await get_or_create_player(TEST_VK_ID)).gold == 500
        assert await get_beast_core_count(TEST_VK_ID) == 100
        assert 'book_fireball' not in await _inventory(player.id)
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
            stored.accuracy = 100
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
