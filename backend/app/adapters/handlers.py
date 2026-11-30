from vkbottle import GroupEventType
from vkbottle.bot import Message, MessageEvent

from app.application import services
from app.application.game import pick_event
from app.adapters.bot import bot
from app.adapters.helpers import battle_status, format_attack, player_status
from app.adapters.keyboards import (
    battle_keyboard, city_keyboard, event_keyboard, event_mode_keyboard, floor_keyboard, start_keyboard,
)


@bot.on.message(text=['Начать', '/start'])
async def start_handler(message: Message) -> None:
    await services.get_or_create_player(message.from_id)
    await message.answer(
        'Ты в Городе — последнем оплоте людей у подножия Башни.',
        keyboard=city_keyboard(),
    )


@bot.on.message(text='Башня')
async def portal_handler(message: Message) -> None:
    player = await services.get_or_create_player(message.from_id)
    await message.answer(
        f'Ты входишь в Башню. За спиной захлопывается дверь.\n'
        f'Этаж {player.current_floor}\n\n{player_status(player)}',
        keyboard=floor_keyboard(player),
    )


@bot.on.message(text='Портал')
async def return_to_city_handler(message: Message) -> None:
    await message.answer(
        'Ты вернулся в Город — последний оплот людей.',
        keyboard=city_keyboard(),
    )


@bot.on.message(text='Выше')
async def up_handler(message: Message) -> None:
    moved, player = await services.move_up(message.from_id)
    if moved:
        text = f'Ты поднялся на этаж {player.current_floor}.'
    else:
        text = 'Путь наверх закрыт — победи Хранителя этажа, чтобы открыть его.'
    await message.answer(text, keyboard=floor_keyboard(player))


@bot.on.message(text='Исследовать')
async def research_handler(message: Message) -> None:
    player = await services.get_or_create_player(message.from_id)
    event = pick_event()
    if event.options:
        await message.answer(event.description, keyboard=event_keyboard(event))
        await message.answer('Выбери действие', keyboard=event_mode_keyboard())
    else:
        await message.answer(event.description, keyboard=floor_keyboard(player))


@bot.on.message(text=['Таверна', 'Гильдия', 'Часовня'])
async def city_placeholder(message: Message) -> None:
    await message.answer('Скоро будет доступно.', keyboard=city_keyboard())


@bot.on.message(text='Ниже')
async def down_handler(message: Message) -> None:
    moved, player = await services.move_down(message.from_id)
    if moved:
        text = f'Ты спустился на этаж {player.current_floor}.'
    else:
        text = 'Ниже некуда — это первый этаж.'
    await message.answer(text, keyboard=floor_keyboard(player))


@bot.on.message(text='Отдых')
async def rest_handler(message: Message) -> None:
    healed, player = await services.rest_player(message.from_id)
    if healed:
        text = f'Ты отдохнул и восстановил силы.\n\n{player_status(player)}'
    else:
        text = 'Ты и так полон сил.'
    await message.answer(text, keyboard=floor_keyboard(player))


@bot.on.message(text='Персонаж')
async def character_placeholder(message: Message) -> None:
    await message.answer('Персонаж откроется в VK Mini App (скоро).')


@bot.on.message(text='Атаковать')
async def attack_handler(message: Message) -> None:
    turn = await services.do_attack(message.from_id)

    if turn.monster is None:
        await message.answer('Бой не начат.', keyboard=floor_keyboard(turn.player))
        return

    log = format_attack(turn.player_hit, 'Ты', 'Атака', turn.monster.name)
    if turn.monster_hit is not None:
        log += '\n' + format_attack(turn.monster_hit, turn.monster.name, 'Атака', 'Ты')

    if turn.victory:
        if turn.monster.is_guardian:
            text = (
                f'{log}\n'
                f'⚔️ {turn.monster.name} повержен! Путь на этаж {turn.player.max_floor} открыт!\n'
                f'+{turn.trophies} 💀, +{turn.reputation} ⭐.\n\n'
                f'{player_status(turn.player)}'
            )
        else:
            text = f'{log}\n⚔️ {turn.monster.name} повержен! +{turn.trophies} 💀, +{turn.reputation} ⭐.\n\n{player_status(turn.player)}'
        kb = floor_keyboard(turn.player)
    elif turn.defeat:
        text = f'{log}\n☠️ Ты погиб. Смерть оставила на тебе шрам.\n\n{player_status(turn.player)}'
        kb = floor_keyboard(turn.player)
    else:
        text = f'{log}\n\n{battle_status(turn.player, turn.monster)}'
        kb = battle_keyboard()

    await message.answer(text, keyboard=kb)


@bot.on.message(text='Побег')
async def flee_handler(message: Message) -> None:
    turn = await services.do_flee(message.from_id)

    if turn.monster is None and not turn.fled:
        await message.answer('Бой не начат.', keyboard=floor_keyboard(turn.player))
        return

    if turn.fled:
        text = f'🏃 Ты сбежал!\n\n{player_status(turn.player)}'
        kb = floor_keyboard(turn.player)
    else:
        log = '🏃 Побег не удался!\n' + format_attack(turn.monster_hit, turn.monster.name, 'Атака', 'Ты')
        if turn.defeat:
            text = f'{log}\n☠️ Ты погиб. Смерть оставила на тебе шрам.\n\n{player_status(turn.player)}'
            kb = floor_keyboard(turn.player)
        else:
            text = f'{log}\n\n{battle_status(turn.player, turn.monster)}'
            kb = battle_keyboard()

    await message.answer(text, keyboard=kb)


@bot.on.raw_event(GroupEventType.MESSAGE_EVENT, dataclass=MessageEvent)
async def event_callback_handler(event: MessageEvent) -> None:
    payload = event.payload
    key = payload['key']
    option_index = payload.get('option', 0)
    vk_id = event.user_id

    if key == 'attack':
        player, monster = await services.start_battle_from_event(vk_id)
        await event.edit_message(battle_status(player, monster), keyboard=battle_keyboard())
        return

    result, player = await services.resolve_and_apply(vk_id, key, option_index)
    await event.edit_message(
        f'{result.text}\n\n{player_status(player)}',
        keyboard=floor_keyboard(player),
    )


@bot.on.message()
async def catch_all(message: Message) -> None:
    player = await services.get_player(message.from_id)
    if player is None:
        await message.answer('Нажми «Начать», чтобы войти в игру.', keyboard=start_keyboard())
    else:
        await message.answer('Неизвестная команда.')
