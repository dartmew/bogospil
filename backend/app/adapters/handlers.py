from sqlalchemy import select

from vkbottle import GroupEventType
from vkbottle.bot import Message, MessageEvent

from app.application.game import (
    monster_attack, pick_event, player_attack, resolve_event, start_battle, try_flee,
)
from app.domain import combat
from app.domain.events import ALL_EVENTS, AttackEvent
from app.infrastructure.battle_repository import BattleRepository
from app.infrastructure.db import async_session
from app.infrastructure.models import Archetype
from app.infrastructure.repositories import PlayerRepository

from app.adapters.bot import bot
from app.adapters.helpers import (
    battle_status, get_or_create_player, get_player, player_status, format_attack, 
)
from app.adapters.keyboards import (
    battle_keyboard, city_keyboard, event_keyboard, event_mode_keyboard, floor_keyboard, start_keyboard,
)

EVENTS_BY_KEY = {cls.key: cls for cls in ALL_EVENTS}


@bot.on.message(text=['Начать', '/start'])
async def start_handler(message: Message) -> None:
    '''Начать — ведёт в Город.'''
    await get_or_create_player(message.from_id)
    await message.answer(
        'Ты в Городе — последнем оплоте людей у подножия Башни.',
        keyboard=city_keyboard(),
    )


@bot.on.message(text='Башня')
async def portal_handler(message: Message) -> None:
    '''Башня — вход в башню, на текущий этаж.'''
    player = await get_or_create_player(message.from_id)
    await message.answer(
        f'Ты входишь в Башню. За спиной захлопывается дверь.\n'
        f'Этаж {player.current_floor}\n\n'
        f'{player_status(player)}',
        keyboard=floor_keyboard(player),
    )


@bot.on.message(text='Портал')
async def return_to_city_handler(message: Message) -> None:
    '''Портал — вернуться в Город.'''
    await message.answer(
        'Ты вернулся в Город — последний оплот людей.',
        keyboard=city_keyboard(),
    )


@bot.on.message(text='Выше')
async def up_handler(message: Message) -> None:
    '''Выше — подъём на этаж выше (если открыт).'''
    vk_id = message.from_id
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        if player.current_floor < player.max_floor:
            player.current_floor += 1
            await repo.save(player)
            answer = f'Ты поднялся на этаж {player.current_floor}.\n\n{player_status(player)}'
        else:
            answer = 'Путь наверх закрыт — победи Хранителя этажа, чтобы открыть его.'
        kb = floor_keyboard(player)
    await message.answer(answer, keyboard=kb)


@bot.on.message(text='Исследовать')
async def research_handler(message: Message) -> None:
    '''Исследовать — случайное событие.'''
    player = await get_or_create_player(message.from_id)
    event = pick_event()
    if event.options:
        await message.answer(event.description, keyboard=event_keyboard(event))
        await message.answer('Выбери действие', keyboard=event_mode_keyboard())
    else:
        await message.answer(event.description, keyboard=floor_keyboard(player))


@bot.on.message(text=['Таверна', 'Гильдия', 'Часовня'])
async def city_placeholder(message: Message) -> None:
    await message.answer('Скоро будет доступно.', keyboard=city_keyboard())


@bot.on.message(text=['Ниже'])
async def floor_placeholder(message: Message) -> None:
    player = await get_or_create_player(message.from_id)
    await message.answer('Скоро будет доступно.', keyboard=floor_keyboard(player))


@bot.on.message(text='Персонаж')
async def character_placeholder(message: Message) -> None:
    await message.answer('Персонаж откроется в VK Mini App (скоро).')


@bot.on.message(text='Отдых')
async def rest_handler(message: Message) -> None:
    '''Отдых — восстанавливает HP до максимума.'''
    vk_id = message.from_id
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        max_hp = combat.max_hp(player.endurance, player.trauma_count)
        if player.hp >= max_hp:
            answer = 'Ты и так полон сил.'
        else:
            player.hp = max_hp
            await repo.save(player)
            answer = f'Ты отдохнул и восстановил силы.\n\n{player_status(player)}'
        kb = floor_keyboard(player)
    await message.answer(answer, keyboard=kb)


@bot.on.raw_event(GroupEventType.MESSAGE_EVENT, dataclass=MessageEvent)
async def event_callback_handler(event: MessageEvent) -> None:
    '''Обработка инлайн-кнопки события.'''
    payload = event.payload
    game_event = EVENTS_BY_KEY[payload['key']]()
    option_index = payload.get('option', 0)
    vk_id = event.user_id

    if isinstance(game_event, AttackEvent):
        player = await get_or_create_player(vk_id)
        async with async_session() as session:
            archetypes = list((await session.execute(select(Archetype))).scalars().all())
            monster = start_battle(player, archetypes)
        await BattleRepository().save(vk_id, monster)
        await event.edit_message(battle_status(player, monster), keyboard=battle_keyboard())
        return

    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        result = resolve_event(player, game_event, option_index)
        await repo.save(player)

    await event.edit_message(
        f'{result.text}\n\n{player_status(player)}',
        keyboard=floor_keyboard(player),
    )


@bot.on.message(text='Атаковать')
async def attack_handler(message: Message) -> None:
    vk_id = message.from_id
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)

        if monster is None:
            answer, kb = 'Бой не начат.', floor_keyboard(player)
        else:
            player_hit = player_attack(player, monster)
            log = format_attack(player_hit, 'Ты', 'Атака', monster.name)

            if monster.hp <= 0:
                await battle_repo.delete(vk_id)
                trophies = 1 + player.current_floor // 2
                rep = 2 + player.current_floor
                player.trophies += trophies
                player.reputation += rep
                await repo.save(player)
                answer = f'{log}\n⚔️ {monster.name} повержен! +{trophies} 💀, +{rep} ⭐.\n\n{player_status(player)}'
                kb = floor_keyboard(player)
            else:
                monster_hit = monster_attack(player, monster)
                log += '\n' + format_attack(monster_hit, monster.name, 'Атака', 'Ты')

                if player.hp <= 0:
                    await battle_repo.delete(vk_id)
                    player.hp = combat.max_hp(player.endurance, player.trauma_count)
                    await repo.save(player)
                    answer = f'{log}\n☠️ Ты погиб.\n\n{player_status(player)}'
                    kb = floor_keyboard(player)
                else:
                    await repo.save(player)
                    await battle_repo.save(vk_id, monster)
                    answer = f'{log}\n\n{battle_status(player, monster)}'
                    kb = battle_keyboard()

    await message.answer(answer, keyboard=kb)


@bot.on.message(text='Побег')
async def flee_handler(message: Message) -> None:
    vk_id = message.from_id
    battle_repo = BattleRepository()
    monster = await battle_repo.get(vk_id)

    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)

        if monster is None:
            answer, kb = 'Бой не начат.', floor_keyboard(player)
        elif try_flee(player, monster):
            await battle_repo.delete(vk_id)
            answer = f'🏃 Ты сбежал!\n\n{player_status(player)}'
            kb = floor_keyboard(player)
        else:
            monster_hit = monster_attack(player, monster)
            log = '🏃 Побег не удался!\n' + format_attack(monster_hit, monster.name, 'Атака', 'Ты')

            if player.hp <= 0:
                await battle_repo.delete(vk_id)
                player.hp = combat.max_hp(player.endurance, player.trauma_count)
                await repo.save(player)
                answer = f'{log}\n☠️ Ты погиб.\n\n{player_status(player)}'
                kb = floor_keyboard(player)
            else:
                await repo.save(player)
                await battle_repo.save(vk_id, monster)
                answer = f'{log}\n\n{battle_status(player, monster)}'
                kb = battle_keyboard()

    await message.answer(answer, keyboard=kb)


@bot.on.message()
async def catch_all(message: Message) -> None:
    '''Любое нераспознанное сообщение.'''
    player = await get_player(message.from_id)
    if player is None:
        await message.answer('Нажми «Начать», чтобы войти в игру.', keyboard=start_keyboard())
    else:
        await message.answer('Неизвестная команда.')
