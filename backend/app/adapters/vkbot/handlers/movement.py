import asyncio

from vkbottle.bot import Message

from app.application import combat, players, progression
from app.application.combat_stats import get_player_passive_bonuses
from app.application.statuses import RestStatus
from app.domain.game import pick_event
from app.adapters.vkbot.art import (
    art_attachment, event_attachment, location_attachment, monster_attachment, random_tower_attachment,
)
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.handlers.common import (
    battle_kb, blocked_while_dead, blocked_while_battling, blocked_while_busy,
    start_delayed_action, complete_rest_after, _rest_tasks,
)
from app.adapters.vkbot.helpers import battle_status, player_status
from app.adapters.vkbot.keyboards import (
    ascent_offer_keyboard, city_keyboard, death_keyboard, event_keyboard, floor_keyboard, rest_keyboard,
)


@bot.on.message(text='Башня')
async def portal_handler(message: Message) -> None:
    player = await players.get_or_create_player(message.from_id)
    status = await player_status(player)
    await message.answer(
        f'Ты входишь в Башню. За спиной захлопывается дверь.\nЭтаж {player.current_floor}\n\n{status}',
        keyboard=floor_keyboard(player), attachment=location_attachment('tower_entrance'),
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
    await message.answer(
        f'Открытие портала… \nСкорость: {player.satiety}%',
        keyboard=floor_keyboard(player), attachment=location_attachment('tower_portal'),
    )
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
    tower_art = location_attachment('tower_up')
    if player.current_floor >= player.max_floor:
        await message.answer(
            'Путь наверх закрыт — победи Хранителя этажа, чтобы открыть его.',
            keyboard=floor_keyboard(player), attachment=tower_art,
        )
        return
    result = await start_delayed_action(message)
    if result is None:
        return
    player, delay = result
    await message.answer(
        f'Поднимаешься… \nСкорость: {player.satiety}%',
        keyboard=floor_keyboard(player), attachment=tower_art,
    )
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
    tower_art = location_attachment('tower_down')
    if player.current_floor <= 1:
        await message.answer(
            'Ниже некуда — это первый этаж.', keyboard=floor_keyboard(player), attachment=tower_art,
        )
        return
    result = await start_delayed_action(message)
    if result is None:
        return
    player, delay = result
    await message.answer(
        f'Спускаешься… \nСкорость: {player.satiety}%',
        keyboard=floor_keyboard(player), attachment=tower_art,
    )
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


@bot.on.message(text='Подняться')
async def ascend_from_offer_handler(message: Message) -> None:
    '''Принять предложение подъёма после победы над Хранителем.'''
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    player = await players.get_or_create_player(message.from_id)
    if not await progression.is_ascent_offered(message.from_id) or player.current_floor >= player.max_floor:
        await progression.clear_ascent_offer(message.from_id)
        await message.answer('Сейчас подниматься некуда.', keyboard=floor_keyboard(player))
        return
    await up_handler(message)


@bot.on.message(text='Исследовать')
async def research_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    if await progression.is_ascent_offered(message.from_id):
        if await blocked_while_busy(message):
            return
        player = await players.get_or_create_player(message.from_id)
        if player.current_floor < player.max_floor:
            await message.answer(
                f'Хранитель этажа {player.current_floor} пал. Лестница ведёт на этаж {player.max_floor}.\n\nПодняться?',
                keyboard=ascent_offer_keyboard(),
                attachment=location_attachment('tower_up'),
            )
            return
        await progression.clear_ascent_offer(message.from_id)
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
        await message.answer(
            f'☠️ Ты мёртв. Воскреснешь через {minutes} мин.',
            keyboard=death_keyboard(), attachment=art_attachment('death'),
        )
        return
    if status == RestStatus.AMBUSH:
        player, monster = await combat.start_rest_ambush(message.from_id)
        await message.answer(
            f'Ты устраиваешься у костра… но не успеваешь сомкнуть глаз: из темноты выходит {monster.name}!\n\n'
            f'{await battle_status(player, monster)}',
            keyboard=await battle_kb(message.from_id),
            attachment=monster_attachment(monster.is_guardian, monster.archetype_key, player.current_floor),
        )
        return
    text = 'Ты устраиваешься у костра и закрываешь глаза…'
    if delay is None:
        text += ' Отдыхать можно сколько угодно — нажми «Прервать отдых», когда захочешь встать.'
    await message.answer(
        text,
        keyboard=rest_keyboard(), attachment=location_attachment('rest_campfire'),
    )
    if delay is not None:
        _rest_tasks[message.from_id] = asyncio.create_task(complete_rest_after(message.from_id, delay))


@bot.on.message(text='Прервать отдых')
async def cancel_rest_handler(message: Message) -> None:
    task = _rest_tasks.pop(message.from_id, None)
    if task is not None:
        task.cancel()
    await progression.cancel_rest(message.from_id)
    player = await players.get_or_create_player(message.from_id)
    await message.answer('Ты прервал отдых.', keyboard=floor_keyboard(player))
