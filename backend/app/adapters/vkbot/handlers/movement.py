import asyncio

from vkbottle.bot import Message

from app.application import players, progression
from app.application.combat_stats import get_player_passive_bonuses
from app.application.statuses import RestStatus
from app.domain.game import pick_event
from app.adapters.vkbot.art import event_attachment, location_attachment, random_tower_attachment
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.handlers.common import (
    blocked_while_dead, blocked_while_battling, blocked_while_busy,
    start_delayed_action, complete_rest_after, _rest_tasks,
)
from app.adapters.vkbot.helpers import player_status
from app.adapters.vkbot.keyboards import (
    city_keyboard, death_keyboard, event_keyboard, floor_keyboard, rest_keyboard,
)


@bot.on.message(text='Башня')
async def portal_handler(message: Message) -> None:
    player = await players.get_or_create_player(message.from_id)
    status = await player_status(player)
    await message.answer(
        f'Ты входишь в Башню. За спиной захлопывается дверь.\nЭтаж {player.current_floor}\n\n{status}',
        keyboard=floor_keyboard(player), attachment=random_tower_attachment(),
    )


@bot.on.message(text='Портал')
async def return_to_city_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    result = await start_delayed_action(message)
    if result is None:
        return
    player, delay = result
    await message.answer(f'Открытие портала… \nСкорость: {player.satiety}%', keyboard=floor_keyboard(player))
    await asyncio.sleep(delay)
    await message.answer(
        'Ты возвращаешься на площадь Города Под Шпилем — последнего оплота Восходящих.',
        keyboard=city_keyboard(), attachment=location_attachment('city'),
    )


@bot.on.message(text='Выше')
async def up_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    player = await players.get_or_create_player(message.from_id)
    if player.current_floor >= player.max_floor:
        await message.answer('Путь наверх закрыт — победи Хранителя этажа, чтобы открыть его.', keyboard=floor_keyboard(player))
        return
    result = await start_delayed_action(message)
    if result is None:
        return
    player, delay = result
    await message.answer(f'Поднимаешься… \nСкорость: {player.satiety}%', keyboard=floor_keyboard(player))
    await asyncio.sleep(delay)
    moved, player = await progression.move_up(message.from_id)
    if moved:
        status = await player_status(player)
        text = f'Ты поднялся на этаж {player.current_floor}.\n\n{status}'
    else:
        text = 'Путь наверх закрыт — победи Хранителя этажа, чтобы открыть его.'
    await message.answer(
        text, keyboard=floor_keyboard(player),
        attachment=random_tower_attachment() if moved else None,
    )


@bot.on.message(text='Ниже')
async def down_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    player = await players.get_or_create_player(message.from_id)
    if player.current_floor <= 1:
        await message.answer('Ниже некуда — это первый этаж.', keyboard=floor_keyboard(player))
        return
    result = await start_delayed_action(message)
    if result is None:
        return
    player, delay = result
    await message.answer(f'Спускаешься… \nСкорость: {player.satiety}%', keyboard=floor_keyboard(player))
    await asyncio.sleep(delay)
    moved, player = await progression.move_down(message.from_id)
    if moved:
        status = await player_status(player)
        text = f'Ты спустился на этаж {player.current_floor}.\n\n{status}'
    else:
        text = 'Ниже некуда — это первый этаж.'
    await message.answer(
        text, keyboard=floor_keyboard(player),
        attachment=random_tower_attachment() if moved else None,
    )


@bot.on.message(text='Исследовать')
async def research_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    result = await start_delayed_action(message, satiety_cost=1)
    if result is None:
        return
    player, delay = result
    await message.answer(f'Исследование, подождите… \nСкорость: {player.satiety}%', keyboard=floor_keyboard(player))
    await asyncio.sleep(delay)
    passives = await get_player_passive_bonuses(message.from_id)
    event = pick_event(encounter_bonus_percent=passives.get('encounter_bonus_percent', 0))
    if event.options:
        await progression.set_event_pending(message.from_id)
        kb = event_keyboard(event)
    else:
        kb = floor_keyboard(player)
    await message.answer(
        event.description, keyboard=kb,
        attachment=event_attachment(event.key, player.current_floor),
    )


@bot.on.message(text='Отдых')
async def rest_handler(message: Message) -> None:
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    status, player, delay = await progression.start_rest(message.from_id)
    if status == RestStatus.DEAD:
        remaining = await progression.death_remaining(message.from_id)
        minutes = (remaining + 59) // 60
        await message.answer(f'☠️ Ты мёртв. Воскреснешь через {minutes} мин.', keyboard=death_keyboard())
        return
    if status == RestStatus.FULL:
        await message.answer('Ты и так полон сил.', keyboard=floor_keyboard(player))
        return
    await message.answer(
        'Ты устраиваешься у костра и закрываешь глаза…',
        keyboard=rest_keyboard(), attachment=random_tower_attachment(),
    )
    _rest_tasks[message.from_id] = asyncio.create_task(complete_rest_after(message.from_id, delay))


@bot.on.message(text='Прервать отдых')
async def cancel_rest_handler(message: Message) -> None:
    task = _rest_tasks.pop(message.from_id, None)
    if task is not None:
        task.cancel()
    await progression.cancel_rest(message.from_id)
    player = await players.get_or_create_player(message.from_id)
    await message.answer('Ты прервал отдых.', keyboard=floor_keyboard(player))
