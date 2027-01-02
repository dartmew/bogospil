import asyncio
from datetime import timedelta

import httpx
from sqlalchemy import select

from app.application import economy
from app.application.food import utc_now
from app.application.inventory import add_item_to_inventory
from app.application.players import get_or_create_player
from app.infrastructure.battle_potion_repository import BattlePotionRepository
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.battle_state_repository import BattleStateRepository
from app.infrastructure.db import async_session, engine
from app.infrastructure.guardian_repository import GuardianRepository
from app.infrastructure.models import Item, Player
from app.infrastructure.redis import redis_client
from app.infrastructure.skill_cooldown_repository import SkillCooldownRepository
from app.main import app

TEST_VK_ID = 900000002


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
    await BattleStateRepository().reset_battle(TEST_VK_ID)


async def _dispose_pools() -> None:
    '''Сбросить пулы соединений (привязаны к текущему циклу событий).'''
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


async def _item_id(key: str) -> int | None:
    async with async_session() as session:
        item = (await session.execute(select(Item).where(Item.key == key))).scalar_one_or_none()
        return item.id if item else None


async def _grant_item(key: str) -> int:
    player = await get_or_create_player(TEST_VK_ID)
    async with async_session() as session:
        item = (await session.execute(select(Item).where(Item.key == key))).scalar_one()
        assert await add_item_to_inventory(session, player.id, item) is True
        await session.commit()
        return item.id


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test')


def test_health(db_ready):
    async def scenario():
        async with _client() as c:
            r = await c.get('/health')
            assert r.status_code == 200
            assert r.json() == {'status': 'ok'}
    run_test(scenario)


def test_get_player_requires_vk_id(db_ready):
    async def scenario():
        async with _client() as c:
            r = await c.get('/players')
            assert r.status_code == 401
    run_test(scenario)


def test_get_player_404(db_ready):
    async def scenario():
        async with _client() as c:
            r = await c.get('/players', params={'vk_user_id': 999999999})
            assert r.status_code == 404
    run_test(scenario)


def test_get_player_ok(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with _client() as c:
            r = await c.get('/players', params={'vk_user_id': TEST_VK_ID})
            assert r.status_code == 200
            body = r.json()
            assert body['vk_id'] == TEST_VK_ID
            assert body['strength'] == 5
            assert body['hp'] > 0
    run_test(scenario)


def test_inventory_ok(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with _client() as c:
            r = await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})
            assert r.status_code == 200
            body = r.json()
            keys = [i['item']['key'] for i in body['inventory']]
            assert 'potion_hp' in keys
            assert 'sword_t1' in keys
            assert 'book_power_strike' in keys
            assert len(body['equipment']) == 11  # 10 прежних слотов + cultivation_technique
            assert body['capacity'] == 10
    run_test(scenario)


def test_equip_and_unequip(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        sword_id = await _item_id('sword_t1')
        async with _client() as c:
            r = await c.post('/players/equipment/main_hand', params={'vk_user_id': TEST_VK_ID},
                             json={'item_id': sword_id})
            assert r.status_code == 200
            r = await c.get('/players', params={'vk_user_id': TEST_VK_ID})
            assert r.json()['attack'] == 15      # 5*2 + урон меча 5
            r = await c.post('/players/equipment/main_hand', params={'vk_user_id': TEST_VK_ID},
                             json={'item_id': None})
            assert r.status_code == 200
    run_test(scenario)


def test_equip_wrong_type_400(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        potion_id = await _item_id('potion_hp')
        async with _client() as c:
            r = await c.post('/players/equipment/main_hand', params={'vk_user_id': TEST_VK_ID},
                             json={'item_id': potion_id})
            assert r.status_code == 400
    run_test(scenario)


def test_cultivation_equip_requires_level_ten_and_swaps(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        first_id = await _grant_item('cult_heavenly_blade')
        second_id = await _grant_item('cult_wind_shadow')
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.max_floor = 9
            await session.commit()
        async with _client() as c:
            r = await c.post('/players/equipment/cultivation_technique',
                             params={'vk_user_id': TEST_VK_ID}, json={'item_id': first_id})
            assert r.status_code == 400
            assert '10-я ступень' in r.json()['detail']

        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.max_floor = 10
            await session.commit()

        async with _client() as c:
            def equipped(body):
                return next(slot['item'] for slot in body['equipment']
                            if slot['slot'] == 'cultivation_technique')

            r = await c.post('/players/equipment/cultivation_technique',
                             params={'vk_user_id': TEST_VK_ID}, json={'item_id': first_id})
            assert r.status_code == 200
            body = (await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})).json()
            assert equipped(body)['key'] == 'cult_heavenly_blade'
            assert 'cult_heavenly_blade' not in {i['item']['key'] for i in body['inventory']}

            r = await c.post('/players/equipment/cultivation_technique',
                             params={'vk_user_id': TEST_VK_ID}, json={'item_id': second_id})
            assert r.status_code == 200
            body = (await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})).json()
            keys = {i['item']['key'] for i in body['inventory']}
            assert equipped(body)['key'] == 'cult_wind_shadow'
            assert 'cult_heavenly_blade' in keys
            assert 'cult_wind_shadow' not in keys

            r = await c.post('/players/equipment/cultivation_technique',
                             params={'vk_user_id': TEST_VK_ID}, json={'item_id': None})
            assert r.status_code == 200
            body = (await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})).json()
            assert equipped(body) is None
            keys = {i['item']['key'] for i in body['inventory']}
            assert {'cult_heavenly_blade', 'cult_wind_shadow'} <= keys
    run_test(scenario)


def test_dual_wield_blades_and_hand_removal_order(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        sword_id = await _item_id('sword_t1')
        dagger_id = await _grant_item('dagger_t1')
        async with _client() as c:
            assert (await c.post('/players/equipment/main_hand', params={'vk_user_id': TEST_VK_ID},
                                 json={'item_id': sword_id})).status_code == 200
            assert (await c.post('/players/equipment/off_hand', params={'vk_user_id': TEST_VK_ID},
                                 json={'item_id': dagger_id})).status_code == 200
            assert (await c.get('/players', params={'vk_user_id': TEST_VK_ID})).json()['attack'] == 18

            # Второе оружие не может остаться без основного.
            r = await c.post('/players/equipment/main_hand', params={'vk_user_id': TEST_VK_ID},
                             json={'item_id': None})
            assert r.status_code == 400
            assert (await c.post('/players/equipment/off_hand', params={'vk_user_id': TEST_VK_ID},
                                 json={'item_id': None})).status_code == 200
            assert (await c.post('/players/equipment/main_hand', params={'vk_user_id': TEST_VK_ID},
                                 json={'item_id': None})).status_code == 200
    run_test(scenario)


def test_arcane_with_seal_but_two_handed_blocks_seal(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        arcane_id = await _grant_item('arcane_t1')
        seal_id = await _grant_item('seal_guard')
        greatsword_id = await _grant_item('greatsword_t1')
        async with _client() as c:
            assert (await c.post('/players/equipment/main_hand', params={'vk_user_id': TEST_VK_ID},
                                 json={'item_id': arcane_id})).status_code == 200
            assert (await c.post('/players/equipment/off_hand', params={'vk_user_id': TEST_VK_ID},
                                 json={'item_id': seal_id})).status_code == 200

            r = await c.post('/players/equipment/main_hand', params={'vk_user_id': TEST_VK_ID},
                             json={'item_id': greatsword_id})
            assert r.status_code == 400
            assert 'Двуручное' in r.json()['detail']
    run_test(scenario)


def test_drop_item_404(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with _client() as c:
            r = await c.post('/players/inventory/999999/drop', params={'vk_user_id': TEST_VK_ID})
            assert r.status_code == 404
    run_test(scenario)


def test_use_potion(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        potion_id = await _item_id('potion_hp')
        async with _client() as c:
            before = await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})
            qty_before = next(i['quantity'] for i in before.json()['inventory']
                              if i['item']['key'] == 'potion_hp')
            r = await c.post(f'/players/inventory/{potion_id}/use', params={'vk_user_id': TEST_VK_ID})
            assert r.status_code == 200
            after = await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})
            qty_after = next(i['quantity'] for i in after.json()['inventory']
                             if i['item']['key'] == 'potion_hp')
            assert qty_after == qty_before - 1
    run_test(scenario)


def test_use_heavenly_core_requires_stat_choice(db_ready):
    async def scenario():
        player = await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            core = (await session.execute(select(Item).where(Item.key == 'heavenly_core'))).scalar_one()
            assert await add_item_to_inventory(session, player.id, core) is True
            await session.commit()
        core_id = await _item_id('heavenly_core')
        async with _client() as c:
            # Без выбора характеристики ядро не расходуется.
            r = await c.post(f'/players/inventory/{core_id}/use', params={'vk_user_id': TEST_VK_ID})
            assert r.status_code == 400
            # Старый query-параметр больше не принимается: он ломал подпись VK.
            r = await c.post(
                f'/players/inventory/{core_id}/use',
                params={'vk_user_id': TEST_VK_ID, 'stat': 'strength'},
            )
            assert r.status_code == 400
            r = await c.post(
                f'/players/inventory/{core_id}/use',
                params={'vk_user_id': TEST_VK_ID}, json={'stat': 'charisma'},
            )
            assert r.status_code == 400
            r = await c.post(
                f'/players/inventory/{core_id}/use',
                params={'vk_user_id': TEST_VK_ID}, json={'stat': 'strength'},
            )
            assert r.status_code == 200
            assert r.json()['stat'] == 'strength'
            assert r.json()['stat_value'] == 6
            r = await c.get('/players', params={'vk_user_id': TEST_VK_ID})
            assert r.json()['strength'] == 6
            inv = await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})
            assert all(i['item']['key'] != 'heavenly_core' for i in inv.json()['inventory'])

            # Небесное ядро также навсегда повышает Концентрацию.
            assert await _grant_item('heavenly_core') == core_id
            r = await c.post(
                f'/players/inventory/{core_id}/use',
                params={'vk_user_id': TEST_VK_ID}, json={'stat': 'concentration'},
            )
            assert r.status_code == 200
            assert r.json()['stat'] == 'concentration'
            assert r.json()['stat_value'] == 6
            r = await c.get('/players', params={'vk_user_id': TEST_VK_ID})
            assert r.json()['concentration'] == 6
    run_test(scenario)


def test_skills_insert_and_remove(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        book_id = await _item_id('book_power_strike')
        async with _client() as c:
            r = await c.post(f'/players/skills/active/0/insert/{book_id}',
                             params={'vk_user_id': TEST_VK_ID})
            assert r.status_code == 200
            r = await c.get('/players/skills', params={'vk_user_id': TEST_VK_ID})
            active0 = next(s for s in r.json()['slots']
                           if s['slot_type'] == 'active' and s['slot_index'] == 0)
            assert active0['skill'] is not None
            r = await c.post('/players/skills/active/0/remove', params={'vk_user_id': TEST_VK_ID})
            assert r.status_code == 200
    run_test(scenario)


def test_concurrent_requests(db_ready):
    '''30 одновременных GET /players — сервер обслуживает всех без падений.'''
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with _client() as c:
            async def hit(_):
                r = await c.get('/players', params={'vk_user_id': TEST_VK_ID})
                return r.status_code

            codes = await asyncio.gather(*[hit(i) for i in range(30)])
            assert codes == [200] * 30
    run_test(scenario)


def test_concurrent_mixed_load(db_ready):
    '''Параллельная смешанная нагрузка: профиль + инвентарь + навыки + каталог.'''
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with _client() as c:
            async def read_profile(_):
                r = await c.get('/players', params={'vk_user_id': TEST_VK_ID})
                return r.status_code

            async def read_inventory(_):
                r = await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})
                return r.status_code

            async def read_skills(_):
                r = await c.get('/players/skills', params={'vk_user_id': TEST_VK_ID})
                return r.status_code

            async def read_catalog(_):
                r = await c.get('/players/skills/catalog')
                return r.status_code

            tasks = []
            for i in range(10):
                tasks.append(read_profile(i))
                tasks.append(read_inventory(i))
                tasks.append(read_skills(i))
                tasks.append(read_catalog(i))
            codes = await asyncio.gather(*tasks)
            assert all(code == 200 for code in codes)
    run_test(scenario)


def test_invalid_json_422(db_ready):
    '''Некорректный JSON в теле — 422, сервер не падает.'''
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with _client() as c:
            r = await c.post('/players/equipment/main_hand', params={'vk_user_id': TEST_VK_ID},
                             content=b'{invalid json', headers={'Content-Type': 'application/json'})
            assert r.status_code == 422
    run_test(scenario)


def test_non_integer_path_422(db_ready):
    '''Нечисловой item_id в пути — 422.'''
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with _client() as c:
            r = await c.post('/players/inventory/abc/use', params={'vk_user_id': TEST_VK_ID})
            assert r.status_code == 422
    run_test(scenario)


def test_equip_unknown_slot_400(db_ready):
    '''Неизвестный слот экипировки — 400.'''
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with _client() as c:
            r = await c.post('/players/equipment/boots', params={'vk_user_id': TEST_VK_ID},
                             json={'item_id': 1})
            assert r.status_code == 400
    run_test(scenario)


def test_load_200_concurrent_requests(db_ready):
    '''Нагрузочный: 200 одновременных GET — все 200, без 5xx и падений.'''
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with _client() as c:
            async def hit(_):
                r = await c.get('/players', params={'vk_user_id': TEST_VK_ID})
                return r.status_code

            codes = await asyncio.gather(*[hit(i) for i in range(200)])
            assert codes == [200] * 200
    run_test(scenario)


def test_player_api_exposes_food_buff_remaining_and_effective_stats(db_ready):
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
        assert result.status.value == 'ok'

        async with _client() as c:
            r = await c.get('/players', params={'vk_user_id': TEST_VK_ID})
            assert r.status_code == 200
            body = r.json()
            assert body['food_buff']['stat'] == 'strength'
            assert body['food_buff']['stat_label'] == 'Сила'
            assert body['food_buff']['name'] == 'Бычье сердце с гарниром'
            assert body['food_buff']['bonus'] == 3
            assert 5300 < body['food_buff']['remaining_seconds'] <= 5400
            assert 5300 < body['food_cooldown_remaining_seconds'] <= 5400
            # В ответе остаётся базовый стат, но боевые производные уже с баффом.
            assert body['strength'] == 5
            assert body['attack'] == 16
            assert (body['hp'], body['max_hp']) == (45, 45)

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
        result = await economy.eat_food(TEST_VK_ID, 'bear_liver')
        assert result.status.value == 'ok'
        async with _client() as c:
            body = (await c.get('/players', params={'vk_user_id': TEST_VK_ID})).json()
            assert body['food_buff']['stat'] == 'endurance'
            assert body['endurance'] == 5
            assert (body['hp'], body['max_hp']) == (60, 60)

            # Бафф Выносливости истёк: HP и максимум снова 45, КД ещё не прошёл.
            async with async_session() as session:
                stored = (await session.execute(
                    select(Player).where(Player.vk_id == TEST_VK_ID)
                )).scalar_one()
                stored.food_buff_until = utc_now() - timedelta(seconds=1)
                await session.commit()
            body = (await c.get('/players', params={'vk_user_id': TEST_VK_ID})).json()
            assert body['food_buff'] is None
            assert (body['hp'], body['max_hp']) == (45, 45)
            assert body['food_cooldown_remaining_seconds'] > 5300
    run_test(scenario)


def test_inventory_api_returns_upgraded_ring_capacity(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 15000
            await session.commit()
        async with _client() as c:
            body = (await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})).json()
            assert body['capacity'] == 10
            first = await economy.buy_ring_upgrade(TEST_VK_ID)
            second = await economy.buy_ring_upgrade(TEST_VK_ID)
            assert first.status.value == 'ok'
            assert second.status.value == 'ok'
            body = (await c.get('/players/inventory', params={'vk_user_id': TEST_VK_ID})).json()
            assert body['capacity'] == 22
    run_test(scenario)


def test_skills_api_reflects_purchased_active_and_passive_slots(db_ready):
    async def scenario():
        await get_or_create_player(TEST_VK_ID)
        async with async_session() as session:
            stored = (await session.execute(
                select(Player).where(Player.vk_id == TEST_VK_ID)
            )).scalar_one()
            stored.gold = 50_000
            await session.commit()
        async with _client() as c:
            body = (await c.get('/players/skills', params={'vk_user_id': TEST_VK_ID})).json()
            assert len([s for s in body['slots'] if s['slot_type'] == 'active']) == 1
            assert len([s for s in body['slots'] if s['slot_type'] == 'passive']) == 2

            active = await economy.buy_active_skill_slot(TEST_VK_ID)
            passive = await economy.buy_passive_skill_slot(TEST_VK_ID)
            assert active.status.value == 'ok'
            assert passive.status.value == 'ok'
            body = (await c.get('/players/skills', params={'vk_user_id': TEST_VK_ID})).json()
            active_slots = [s for s in body['slots'] if s['slot_type'] == 'active']
            passive_slots = [s for s in body['slots'] if s['slot_type'] == 'passive']
            assert [s['slot_index'] for s in active_slots] == [0, 1]
            assert [s['slot_index'] for s in passive_slots] == [0, 1, 2]
            assert all(s['skill'] is None for s in active_slots + passive_slots)
    run_test(scenario)
