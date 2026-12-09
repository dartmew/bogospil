import asyncio
import random

from vkbottle import GroupEventType
from vkbottle.bot import Message, MessageEvent

from app.application import services
from app.application.game import pick_event
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.helpers import battle_status, format_attack, player_status, chapel_menu
from app.adapters.vkbot.keyboards import (
    battle_keyboard, city_keyboard, death_keyboard, event_keyboard,
    floor_keyboard, start_keyboard, tavern_keyboard, guild_keyboard,
    confirm_flee_keyboard, rest_keyboard, chapel_keyboard, confirm_trauma_keyboard,
    potions_keyboard,
)


async def battle_kb(vk_id: int) -> str:
    '''Боевая клавиатура с активными навыками игрока.'''
    skills = await services.get_active_skills(vk_id)
    return battle_keyboard(skills)


async def is_active_skill(event) -> bool:
    '''Правило: текст — имя активного навыка игрока в бою.'''
    if not await services.is_battling(event.from_id):
        return False
    skills = await services.get_active_skills(event.from_id)
    return any(s['name'] == event.text for s in skills)


async def blocked_while_dead(message: Message) -> bool:
    remaining = await services.death_remaining(message.from_id)
    if remaining is not None:
        minutes = (remaining + 59) // 60
        await message.answer(f'☠️ Ты мёртв. Воскреснешь через {minutes} мин.', keyboard=death_keyboard())
        return True
    return False


async def blocked_while_battling(message: Message) -> bool:
    if await services.is_battling(message.from_id):
        await message.answer('Ты в бою! Атакуй или сбеги.', keyboard=await battle_kb(message.from_id))
        return True
    return False


async def blocked_while_busy(message: Message) -> bool:
    if await services.is_busy(message.from_id):
        player = await services.get_or_create_player(message.from_id)
        await message.answer('Действие уже выполняется…', keyboard=floor_keyboard(player))
        return True
    return False


@bot.on.message(text=['Начать', '/start'])
async def start_handler(message: Message) -> None:
    await services.get_or_create_player(message.from_id)
    await message.answer('Ты в Городе — последнем оплоте людей у подножия Башни.', keyboard=city_keyboard())


@bot.on.message(text='Башня')
async def portal_handler(message: Message) -> None:
    player = await services.get_or_create_player(message.from_id)
    await message.answer(
        f'Ты входишь в Башню. За спиной захлопывается дверь.\nЭтаж {player.current_floor}\n\n{player_status(player)}',
        keyboard=floor_keyboard(player),
    )


@bot.on.message(text='Портал')
async def return_to_city_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    reason, player, delay = await services.try_start_action(message.from_id)
    if reason == 'event':
        await message.answer('Сначала разберись с текущим событием.', keyboard=floor_keyboard(player))
        return
    if reason == 'action':
        await message.answer('Действие уже выполняется…', keyboard=floor_keyboard(player))
        return
    await message.answer(f'Открытие портала… \nСкорость: {player.satiety}%', keyboard=floor_keyboard(player))
    await asyncio.sleep(delay)
    await message.answer('Ты вернулся в Город — последний оплот людей.', keyboard=city_keyboard())


@bot.on.message(text='Выше')
async def up_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    player = await services.get_or_create_player(message.from_id)
    if player.current_floor >= player.max_floor:
        await message.answer('Путь наверх закрыт — победи Хранителя этажа, чтобы открыть его.', keyboard=floor_keyboard(player))
        return
    reason, player, delay = await services.try_start_action(message.from_id)
    if reason == 'event':
        await message.answer('Сначала разберись с текущим событием.', keyboard=floor_keyboard(player))
        return
    if reason == 'action':
        await message.answer('Действие уже выполняется…', keyboard=floor_keyboard(player))
        return
    await message.answer(f'Поднимаешься… \nСкорость: {player.satiety}%', keyboard=floor_keyboard(player))
    await asyncio.sleep(delay)
    moved, player = await services.move_up(message.from_id)
    if moved:
        text = f'Ты поднялся на этаж {player.current_floor}.\n\n{player_status(player)}'
    else:
        text = 'Путь наверх закрыт — победи Хранителя этажа, чтобы открыть его.'
    await message.answer(text, keyboard=floor_keyboard(player))


@bot.on.message(text='Ниже')
async def down_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    player = await services.get_or_create_player(message.from_id)
    if player.current_floor <= 1:
        await message.answer('Ниже некуда — это первый этаж.', keyboard=floor_keyboard(player))
        return
    reason, player, delay = await services.try_start_action(message.from_id)
    if reason == 'event':
        await message.answer('Сначала разберись с текущим событием.', keyboard=floor_keyboard(player))
        return
    if reason == 'action':
        await message.answer('Действие уже выполняется…', keyboard=floor_keyboard(player))
        return
    await message.answer(f'Спускаешься… \nСкорость: {player.satiety}%', keyboard=floor_keyboard(player))
    await asyncio.sleep(delay)
    moved, player = await services.move_down(message.from_id)
    if moved:
        text = f'Ты спустился на этаж {player.current_floor}.\n\n{player_status(player)}'
    else:
        text = 'Ниже некуда — это первый этаж.'
    await message.answer(text, keyboard=floor_keyboard(player))


@bot.on.message(text='Исследовать')
async def research_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    reason, player, delay = await services.try_start_action(message.from_id, satiety_cost=1)
    if reason == 'event':
        await message.answer('Сначала разберись с текущим событием.', keyboard=floor_keyboard(player))
        return
    if reason == 'action':
        await message.answer('Действие уже выполняется…', keyboard=floor_keyboard(player))
        return
    await message.answer(f'Исследование, подождите… \nСкорость: {player.satiety}%', keyboard=floor_keyboard(player))
    await asyncio.sleep(delay)
    event = pick_event()
    if event.options:
        await services.set_event_pending(message.from_id)
        kb = event_keyboard(event)
    else:
        kb = floor_keyboard(player)
    await message.answer(event.description, keyboard=kb)


@bot.on.message(text='В город')
async def back_to_city_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    await message.answer('Ты вернулся в Город — последний оплот людей.', keyboard=city_keyboard())


@bot.on.message(text='Отдых')
async def rest_handler(message: Message) -> None:
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    status, player, delay = await services.start_rest(message.from_id)
    if status == 'dead':
        remaining = await services.death_remaining(message.from_id)
        minutes = (remaining + 59) // 60
        await message.answer(f'☠️ Ты мёртв. Воскреснешь через {minutes} мин.', keyboard=death_keyboard())
        return
    if status == 'full':
        await message.answer('Ты и так полон сил.', keyboard=floor_keyboard(player))
        return
    await message.answer('Ты устраиваешься у костра и закрываешь глаза…', keyboard=rest_keyboard())
    asyncio.create_task(complete_rest_after(message.from_id, delay))


@bot.on.message(text='Прервать отдых')
async def cancel_rest_handler(message: Message) -> None:
    await services.cancel_rest(message.from_id)
    player = await services.get_or_create_player(message.from_id)
    await message.answer('Ты прервал отдых.', keyboard=floor_keyboard(player))


async def complete_rest_after(vk_id: int, delay: int) -> None:
    await asyncio.sleep(delay)
    player = await services.complete_rest(vk_id)
    if player is not None:
        await bot.api.messages.send(
            user_id=vk_id,
            random_id=random.getrandbits(31),
            message=f'Тебе стало лучше.\n\n{player_status(player)}',
            keyboard=floor_keyboard(player),
        )


@bot.on.message(text='Таверна')
async def tavern_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    await message.answer('Ты в таверне. Хлеб: полная сытость за 15 золота.', keyboard=tavern_keyboard())


@bot.on.message(text='Поесть')
async def eat_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    status, player = await services.eat_food(message.from_id)
    if status == 'full':
        text = 'Ты и так сыт.'
    elif status == 'no_gold':
        text = 'Не хватает золота (нужно 15).'
    else:
        text = 'Ты съел хлеб и наелся досыта.'
    await message.answer(text, keyboard=tavern_keyboard())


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
                f'{log}\n⚔️ {turn.monster.name} повержен! Путь на этаж {turn.player.max_floor} открыт!\n'
                f'+{turn.trophies} 💀, +{turn.reputation} ⭐.\n\n{player_status(turn.player)}'
            )
        else:
            text = f'{log}\n⚔️ {turn.monster.name} повержен! +{turn.trophies} 💀, +{turn.reputation} ⭐.\n\n{player_status(turn.player)}'
        
        if turn.loot_lost:
            text += '\n⚠️ Рюкзак полон — добыча потеряна.'
        kb = floor_keyboard(turn.player)
    elif turn.defeat:
        lost_line = f'Ты потерял {turn.lost_stat}.\n' if turn.lost_stat else ''
        await message.answer(f'{log}\n💀 Вы проиграли бой: {turn.monster.name}.')
        await message.answer(
            f'☠️ Ты погиб.\nСмерть оставила шрам - получена травма.\n{lost_line}Воскреснешь через 5 минут.',
            keyboard=death_keyboard(),
        )
        asyncio.create_task(resurrect_later(message.from_id))
        return
    else:
        text = f'{log}\n\n{battle_status(turn.player, turn.monster)}'
        kb = await battle_kb(message.from_id)

    await message.answer(text, keyboard=kb)


@bot.on.message(func=is_active_skill)
async def use_skill_button_handler(message: Message) -> None:
    skills = await services.get_active_skills(message.from_id)
    skill = next(s for s in skills if s['name'] == message.text)
    turn = await services.use_skill(message.from_id, skill['skill_id'])

    if turn.on_cooldown:
        await message.answer(
            f'⏳ Навык «{turn.skill_name}» перезаряжается ({turn.cooldown_remaining} х.)',
            keyboard=await battle_kb(message.from_id),
        )
        return
    if turn.monster is None:
        await message.answer('Бой не начат.', keyboard=floor_keyboard(turn.player))
        return

    log = format_attack(turn.player_hit, 'Ты', f'Навык «{turn.skill_name}»', turn.monster.name)
    if turn.monster_hit is not None:
        log += '\n' + format_attack(turn.monster_hit, turn.monster.name, 'Атака', 'Ты')

    if turn.victory:
        if turn.monster.is_guardian:
            text = (
                f'{log}\n⚔️ {turn.monster.name} повержен! Путь на этаж {turn.player.max_floor} открыт!\n'
                f'+{turn.trophies} 💀, +{turn.reputation} ⭐.\n\n{player_status(turn.player)}'
            )
        else:
            text = f'{log}\n⚔️ {turn.monster.name} повержен! +{turn.trophies} 💀, +{turn.reputation} ⭐.\n\n{player_status(turn.player)}'
        
        if turn.loot_lost:
            text += '\n⚠️ Рюкзак полон — добыча потеряна.'
        kb = floor_keyboard(turn.player)
    elif turn.defeat:
        lost_line = f'Ты потерял {turn.lost_stat}.\n' if turn.lost_stat else ''
        await message.answer(f'{log}\n💀 Вы проиграли бой: {turn.monster.name}.')
        await message.answer(
            f'☠️ Ты погиб.\nСмерть оставила шрам - получена травма.\n{lost_line}Воскреснешь через 5 минут.',
            keyboard=death_keyboard(),
        )
        asyncio.create_task(resurrect_later(message.from_id))
        return
    else:
        text = f'{log}\n\n{battle_status(turn.player, turn.monster)}'
        kb = await battle_kb(message.from_id)

    await message.answer(text, keyboard=kb)


@bot.on.message(text='Зелья')
async def potions_handler(message: Message) -> None:
    potions = await services.get_potions(message.from_id)
    if not potions:
        await message.answer('У тебя нет зелий.', keyboard=await battle_kb(message.from_id))
        return
    lines = '\n'.join(f'🧪 {p["name"]} ×{p["quantity"]}' for p in potions)
    await message.answer(f'Твои зелья:\n{lines}', keyboard=potions_keyboard(potions))


@bot.on.message(text='Побег')
async def flee_handler(message: Message) -> None:
    await message.answer('Ты уверен, что хочешь сбежать?', keyboard=confirm_flee_keyboard())


@bot.on.message(text='Подтвердить')
async def confirm_flee_handler(message: Message) -> None:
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
            lost_line = f'Ты потерял {turn.lost_stat}.\n' if turn.lost_stat else ''
            await message.answer(f'{log}\n💀 Вы проиграли бой: {turn.monster.name}.')
            await message.answer(
                f'☠️ Ты погиб.\nСмерть оставила шрам - получена травма.\n{lost_line}Воскреснешь через 5 минут.',
                keyboard=death_keyboard(),
            )
            asyncio.create_task(resurrect_later(message.from_id))
            return
        else:
            text = f'{log}\n\n{battle_status(turn.player, turn.monster)}'
            kb = await battle_kb(message.from_id)

    await message.answer(text, keyboard=kb)


@bot.on.message(text='Отмена')
async def cancel_flee_handler(message: Message) -> None:
    battle = await services.get_battle(message.from_id)
    if battle is None:
        player = await services.get_or_create_player(message.from_id)
        await message.answer('Бой не начат.', keyboard=floor_keyboard(player))
        return
    player, monster = battle
    await message.answer(battle_status(player, monster), keyboard=await battle_kb(message.from_id))


@bot.on.raw_event(GroupEventType.MESSAGE_EVENT, dataclass=MessageEvent)
async def event_callback_handler(event: MessageEvent) -> None:
    payload = event.payload
    vk_id = event.user_id

    if payload.get('action') == 'potion':
        status, player, healed = await services.use_potion(vk_id, payload['item_id'])
        if status == 'ok':
            battle = await services.get_battle(vk_id)
            if battle is None:
                text = f'🧪 Ты выпил зелье. +{healed} ❤️.\n\n{player_status(player)}'
                kb = floor_keyboard(player)
            else:
                p, m = battle
                text = f'🧪 Ты выпил зелье. +{healed} ❤️.\n\n{battle_status(p, m)}'
                kb = await battle_kb(vk_id)
        elif status == 'already_used':
            text = 'Ты уже пил зелье в этот ход.'
            kb = await battle_kb(vk_id)
        else:
            text = 'У тебя нет такого зелья.'
            kb = await battle_kb(vk_id)
        await event.edit_message(text, keyboard=kb)
        return

    if payload.get('action') == 'back':
        battle = await services.get_battle(vk_id)
        if battle is None:
            player = await services.get_or_create_player(vk_id)
            await event.edit_message('Бой не начат.', keyboard=floor_keyboard(player))
        else:
            p, m = battle
            await event.edit_message(battle_status(p, m), keyboard=await battle_kb(vk_id))
        return

    key = payload['key']
    option_index = payload.get('option', 0)

    if not await services.is_event_pending(vk_id):
        return
    await services.clear_event_pending(vk_id)

    if key == 'attack':
        if option_index == 0:
            player, monster = await services.start_battle_from_event(vk_id)
            await bot.api.messages.send(
                user_id=vk_id,
                random_id=random.getrandbits(31),
                message=battle_status(player, monster),
                keyboard=await battle_kb(vk_id),
            )
        else:
            success, player, monster = await services.try_sneak(vk_id)
            if success:
                await bot.api.messages.send(
                    user_id=vk_id,
                    random_id=random.getrandbits(31),
                    message=f'Ты бесшумно прокрался мимо.\n\n{player_status(player)}',
                    keyboard=floor_keyboard(player),
                )
            else:
                await bot.api.messages.send(
                    user_id=vk_id,
                    random_id=random.getrandbits(31),
                    message=f'{monster.name} заметил тебя!\n\n{battle_status(player, monster)}',
                    keyboard=await battle_kb(vk_id),
                )
        return

    result, player = await services.resolve_and_apply(vk_id, key, option_index)
    await event.edit_message(f'{result.text}\n\n{player_status(player)}', keyboard=floor_keyboard(player))


async def resurrect_later(vk_id: int, seconds: int = 300) -> None:
    await asyncio.sleep(seconds)
    player = await services.resurrect_player(vk_id)
    if player is not None:
        await bot.api.messages.send(
            user_id=vk_id,
            random_id=random.getrandbits(31),
            message=f'✨ Ты воскрес!\n\n{player_status(player)}',
            keyboard=floor_keyboard(player),
        )


STAT_FIELDS = {
    'Зелье силы': 'strength',
    'Зелье ловкости': 'agility',
    'Зелье выносливости': 'endurance',
}

STAT_NAMES = {'strength': 'Сила', 'agility': 'Ловкость', 'endurance': 'Выносливость'}


@bot.on.message(text='Гильдия')
async def guild_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    player = await services.get_or_create_player(message.from_id)
    await message.answer(
        f'Ты в гильдии. Зелья улучшения характеристик:\n'
        f'⭐ У тебя: {player.reputation}\n\n'
        f'🧪 Зелье силы — {(player.strength_purchases + 1) * 50} ⭐\n'
        f'🧪 Зелье ловкости — {(player.agility_purchases + 1) * 50} ⭐\n'
        f'🧪 Зелье выносливости — {(player.endurance_purchases + 1) * 50} ⭐',
        keyboard=guild_keyboard(),
    )


@bot.on.message(text=['Зелье силы', 'Зелье ловкости', 'Зелье выносливости'])
async def buy_stat_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    stat_field = STAT_FIELDS[message.text]
    status, player = await services.buy_stat(message.from_id, stat_field)
    if status == 'no_reputation':
        text = 'Не хватает репутации.'
    else:
        text = f'Ты выпил зелье. {STAT_NAMES[stat_field]} +1.\n⭐ Осталось: {player.reputation}'
    await message.answer(text, keyboard=guild_keyboard())


@bot.on.message(text='Часовня')
async def chapel_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    player = await services.get_or_create_player(message.from_id)
    free = await services.is_trauma_free_available(message.from_id)
    await message.answer(chapel_menu(player, free), keyboard=chapel_keyboard())


@bot.on.message(text='Снять травмы')
async def confirm_remove_trauma_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    player = await services.get_or_create_player(message.from_id)
    if player.trauma_count <= 0:
        await message.answer('У тебя нет травм.', keyboard=chapel_keyboard())
        return
    await message.answer('Точно снять все травмы?', keyboard=confirm_trauma_keyboard())


@bot.on.message(text='Да')
async def remove_trauma_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    status, player = await services.remove_trauma(message.from_id)
    if status == 'no_trauma':
        result = 'У тебя нет травм.'
    elif status == 'no_reputation':
        result = 'Не хватает репутации (нужно 50).'
    elif status == 'free':
        result = 'Ты снял все травмы бесплатно. Здоровье восстановлено.'
    else:
        result = 'Ты снял все травмы за 50 ⭐. Здоровье восстановлено.'
    free = await services.is_trauma_free_available(message.from_id)
    await message.answer(f'{result}\n\n{chapel_menu(player, free)}', keyboard=chapel_keyboard())


@bot.on.message(text='Нет')
async def cancel_remove_trauma_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    if await blocked_while_busy(message):
        return
    player = await services.get_or_create_player(message.from_id)
    free = await services.is_trauma_free_available(message.from_id)
    await message.answer(chapel_menu(player, free), keyboard=chapel_keyboard())


@bot.on.message()
async def catch_all(message: Message) -> None:
    player = await services.get_player(message.from_id)
    if player is None:
        await message.answer('Нажми «Начать», чтобы войти в игру.', keyboard=start_keyboard())
    else:
        await message.answer('Неизвестная команда.')