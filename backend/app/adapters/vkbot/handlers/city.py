from vkbottle.bot import Message

from app.application import economy, players, progression
from app.application.statuses import BuyStatus, EatStatus, TraumaStatus
from app.adapters.vkbot.art import location_attachment
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.handlers.common import blocked, blocked_while_dead, blocked_while_battling
from app.adapters.vkbot.helpers import chapel_menu
from app.adapters.vkbot.keyboards import (
    chapel_keyboard, city_keyboard, confirm_trauma_keyboard, guild_keyboard,
    start_keyboard, tavern_keyboard,
)


STAT_FIELDS = {
    'Зелье силы': 'strength',
    'Зелье ловкости': 'agility',
    'Зелье выносливости': 'endurance',
}

STAT_NAMES = {'strength': 'Сила', 'agility': 'Ловкость', 'endurance': 'Выносливость'}


@bot.on.message(text='В город')
async def back_to_city_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    await message.answer(
        'Ты вернулся в Город — последний оплот людей.',
        keyboard=city_keyboard(), attachment=location_attachment('city'),
    )


@bot.on.message(text='Таверна')
async def tavern_handler(message: Message) -> None:
    if await blocked(message):
        return
    await message.answer(
        'Ты в таверне. Хлеб: полная сытость за 15 золота.',
        keyboard=tavern_keyboard(), attachment=location_attachment('tavern'),
    )


@bot.on.message(text='Поесть')
async def eat_handler(message: Message) -> None:
    if await blocked(message):
        return
    status, player = await economy.eat_food(message.from_id)
    if status == EatStatus.FULL:
        text = 'Ты и так сыт.'
    elif status == EatStatus.NO_GOLD:
        text = 'Не хватает золота (нужно 15).'
    else:
        text = 'Ты съел хлеб и наелся досыта.'
    await message.answer(text, keyboard=tavern_keyboard())


@bot.on.message(text='Персонаж')
async def character_placeholder(message: Message) -> None:
    await message.answer('Персонаж откроется в VK Mini App (скоро).')


@bot.on.message(text='Гильдия')
async def guild_handler(message: Message) -> None:
    if await blocked(message):
        return
    player = await players.get_or_create_player(message.from_id)
    await message.answer(
        f'Ты в гильдии. Зелья улучшения характеристик:\n'
        f'⭐ У тебя: {player.reputation}\n\n'
        f'🧪 Зелье силы — {(player.strength_purchases + 1) * 50} ⭐\n'
        f'🧪 Зелье ловкости — {(player.agility_purchases + 1) * 50} ⭐\n'
        f'🧪 Зелье выносливости — {(player.endurance_purchases + 1) * 50} ⭐',
        keyboard=guild_keyboard(), attachment=location_attachment('guild'),
    )


@bot.on.message(text=['Зелье силы', 'Зелье ловкости', 'Зелье выносливости'])
async def buy_stat_handler(message: Message) -> None:
    if await blocked(message):
        return
    stat_field = STAT_FIELDS[message.text]
    status, player = await economy.buy_stat(message.from_id, stat_field)
    if status == BuyStatus.NO_REPUTATION:
        text = 'Не хватает репутации.'
    else:
        text = f'Ты выпил зелье. {STAT_NAMES[stat_field]} +1.\n⭐ Осталось: {player.reputation}'
    await message.answer(text, keyboard=guild_keyboard())


@bot.on.message(text='Часовня')
async def chapel_handler(message: Message) -> None:
    if await blocked(message):
        return
    player = await players.get_or_create_player(message.from_id)
    free = await progression.is_trauma_free_available(message.from_id)
    await message.answer(chapel_menu(player, free), keyboard=chapel_keyboard(), attachment=location_attachment('chapel'))


@bot.on.message(text='Снять травмы')
async def confirm_remove_trauma_handler(message: Message) -> None:
    if await blocked(message):
        return
    player = await players.get_or_create_player(message.from_id)
    if player.trauma_count <= 0:
        await message.answer('У тебя нет травм.', keyboard=chapel_keyboard())
        return
    await message.answer('Точно снять все травмы?', keyboard=confirm_trauma_keyboard())


@bot.on.message(text='Да')
async def remove_trauma_handler(message: Message) -> None:
    if await blocked(message):
        return
    status, player = await economy.remove_trauma(message.from_id)
    if status == TraumaStatus.NO_TRAUMA:
        result = 'У тебя нет травм.'
    elif status == TraumaStatus.NO_REPUTATION:
        result = 'Не хватает репутации (нужно 50).'
    elif status == TraumaStatus.FREE:
        result = 'Ты снял все травмы бесплатно. Здоровье восстановлено.'
    else:
        result = 'Ты снял все травмы за 50 ⭐. Здоровье восстановлено.'
    free = await progression.is_trauma_free_available(message.from_id)
    await message.answer(f'{result}\n\n{chapel_menu(player, free)}', keyboard=chapel_keyboard())


@bot.on.message(text='Нет')
async def cancel_remove_trauma_handler(message: Message) -> None:
    if await blocked(message):
        return
    player = await players.get_or_create_player(message.from_id)
    free = await progression.is_trauma_free_available(message.from_id)
    await message.answer(chapel_menu(player, free), keyboard=chapel_keyboard())


@bot.on.message()
async def catch_all(message: Message) -> None:
    player = await players.get_player(message.from_id)
    if player is None:
        await message.answer('Нажми «Начать», чтобы войти в игру.', keyboard=start_keyboard())
    else:
        await message.answer('Неизвестная команда.')
