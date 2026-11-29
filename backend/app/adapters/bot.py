import asyncio
import logging
import random

from vkbottle import Callback, GroupEventType, Keyboard, KeyboardButtonColor, Text
from vkbottle.bot import Bot, Message, MessageEvent

from app.application.game import pick_event, resolve_event
from app.config import settings
from app.domain import combat
from app.domain.events import ALL_EVENTS, AttackEvent, ResearchEvent
from app.infrastructure.db import async_session
from app.infrastructure.models import Player
from app.infrastructure.repositories import PlayerRepository

logging.basicConfig(level=logging.INFO)

EVENTS_BY_KEY = {cls.key: cls for cls in ALL_EVENTS}

bot = Bot(token=settings.vk_token)


async def get_or_create_player(vk_id: int) -> Player:
    '''Достаёт игрока из БД или создаёт нового.'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        player = await repo.get_by_vk_id(vk_id)
        if player is None:
            player = await repo.create(vk_id)
        return player


async def get_player(vk_id: int) -> Player | None:
    '''Достаёт игрока из БД (без создания).'''
    async with async_session() as session:
        repo = PlayerRepository(session)
        return await repo.get_by_vk_id(vk_id)


def start_keyboard() -> str:
    '''Клавиатура с кнопкой «Начать».'''
    return (
        Keyboard(one_time=True, inline=False)
        .add(Text('Начать'), color=KeyboardButtonColor.POSITIVE)
        .get_json()
    )


def city_keyboard() -> str:
    '''Хаб «Город».'''
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Башня'), color=KeyboardButtonColor.POSITIVE)
        .add(Text('Гильдия'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('Таверна'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('Часовня'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('Персонаж'))
        .get_json()
    )


def floor_keyboard(player: Player) -> str:
    '''Кнопки на этаже (цвет «Выше» зависит от доступа).'''
    can_go_up = player.current_floor < player.max_floor
    can_go_down = player.current_floor > 1
    up_color = KeyboardButtonColor.PRIMARY if can_go_up else KeyboardButtonColor.NEGATIVE
    down_color = KeyboardButtonColor.PRIMARY if can_go_down else KeyboardButtonColor.NEGATIVE
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Исследовать'), color=KeyboardButtonColor.POSITIVE)
        .row()
        .add(Text('Выше'), color=up_color)
        .add(Text('Ниже'), color=down_color)
        .row()
        .add(Text('Портал'), color=KeyboardButtonColor.POSITIVE)
        .add(Text('Отдых'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('Персонаж'))
        .get_json()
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
            answer = f'Ты поднялся на этаж {player.current_floor}.'
        else:
            answer = 'Путь наверх закрыт — победи Хранителя этажа, чтобы открыть его.'
        kb = floor_keyboard(player)
    await message.answer(answer, keyboard=kb)


def event_keyboard(event: ResearchEvent) -> str:
    '''Инлайн-клавиатура события (callback-кнопки).'''
    kb = Keyboard(inline=True)
    for i, option in enumerate(event.options):
        kb.add(Callback(option.label, payload={'key': event.key, 'option': i}))
    return kb.get_json()


def event_mode_keyboard() -> str:
    '''Нижняя клавиатура во время события — только «Персонаж».'''
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Персонаж'))
        .get_json()
    )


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
    '''Портал — на текущий этаж.'''
    player = await get_or_create_player(message.from_id)
    await message.answer(
        f'Ты на этаже {player.current_floor}.',
        keyboard=floor_keyboard(player),
    )


@bot.on.message(text='Портал')
async def return_to_city_handler(message: Message) -> None:
    '''Портал — вернуться в Город.'''
    await message.answer(
        'Ты вернулся в Город — последний оплот людей.',
        keyboard=city_keyboard(),
    )


@bot.on.message(text='Исследовать')
async def research_handler(message: Message) -> None:
    '''Исследовать — случайное событие.'''
    player = await get_or_create_player(message.from_id)
    event = pick_event()
    if event.options:
        # активное событие: инлайн-кнопки + нижняя «Персонаж»
        await message.answer(event.description, keyboard=event_keyboard(event))
        await message.answer('Выбери действие', keyboard=event_mode_keyboard())
    else:
        # пустое событие: просто описание + возврат на этаж
        await message.answer(event.description, keyboard=floor_keyboard(player))


@bot.on.message(text=['Таверна', 'Гильдия', 'Часовня'])
async def city_placeholder(message: Message) -> None:
    await message.answer('Скоро будет доступно.', keyboard=city_keyboard())


@bot.on.message(text=['Ниже', 'Отдых'])
async def floor_placeholder(message: Message) -> None:
    player = await get_or_create_player(message.from_id)
    await message.answer('Скоро будет доступно.', keyboard=floor_keyboard(player))


@bot.on.message(text='Персонаж')
async def character_placeholder(message: Message) -> None:
    await message.answer('Персонаж откроется в VK Mini App (скоро).')


def satiety_bar(satiety: int) -> str:
    '''Шкала сытости (0–100) → 10 квадратиков.'''
    filled = max(0, min(10, round(satiety / 10)))
    return '■' * filled + '□' * (10 - filled)


def player_status(player: Player) -> str:
    '''Строка статуса персонажа на этаже.'''
    max_hp = combat.max_hp(player.endurance, player.trauma_count)
    return (
        f'Этаж {player.current_floor}\n'
        f'❤️ {player.hp}/{max_hp}   ⭐{player.reputation}\n'
        f'🍖 {satiety_bar(player.satiety)}\n'
    )


@bot.on.raw_event(GroupEventType.MESSAGE_EVENT, dataclass=MessageEvent)
async def event_callback_handler(event: MessageEvent) -> None:
    '''Обработка инлайн-кнопки события.'''
    payload = event.payload
    game_event = EVENTS_BY_KEY[payload['key']]()
    option_index = payload.get('option', 0)
    vk_id = event.user_id

    if isinstance(game_event, AttackEvent):
        player = await get_or_create_player(vk_id)
        await event.edit_message(
            f'Бой будет реализован в следующем шаге.\n\n{player_status(player)}',
            keyboard=floor_keyboard(player),
        )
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


@bot.on.message()
async def catch_all(message: Message) -> None:
    '''Любое нераспознанное сообщение.'''
    player = await get_player(message.from_id)
    if player is None:
        await message.answer('Нажми «Начать», чтобы войти в игру.', keyboard=start_keyboard())
    else:
        await message.answer('Неизвестная команда.')


async def main() -> None:
    await bot.run_polling()


if __name__ == '__main__':
    asyncio.run(main())
