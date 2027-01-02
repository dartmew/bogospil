from vkbottle.bot import Message

from app.application import alchemy, economy, pavilion, players, progression, shop
from app.application.food import FOOD_BY_KEY, FOOD_BY_NAME, FOOD_OFFERS, STAT_LABELS, format_duration
from app.application.statuses import (
    BuyStatus, EatStatus, PavilionStatus, RingUpgradeStatus, ShopStatus, SkillSlotStatus,
    SmeltStatus, TraumaStatus,
)
from app.application.inventory import (
    RING_UPGRADE_CAPACITY_BONUS, next_ring_upgrade_price, ring_capacity,
)
from app.application.skills import (
    ACTIVE_SKILL_SLOT_PRICE, MAX_ACTIVE_SKILL_SLOTS, PURCHASABLE_ACTIVE_SKILL_SLOTS,
)
from app.adapters.vkbot.art import location_attachment
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.handlers.common import blocked, blocked_while_dead, blocked_while_battling
from app.adapters.vkbot.helpers import chapel_menu
from app.adapters.vkbot.keyboards import (
    MINI_APP_URL, PAVILION_BOOK_BUY_PREFIX, PAVILION_CULTIVATION_BUY_PREFIX,
    alchemy_keyboard, chapel_keyboard, character_app_keyboard, city_keyboard, confirm_trauma_keyboard,
    guild_keyboard, pavilion_category_keyboard, pavilion_cultivation_keyboard, pavilion_home_keyboard,
    sect_quarter_back_keyboard, sect_quarter_keyboard,
    shop_keyboard, shop_sell_keyboard, skill_slots_keyboard, start_keyboard, tavern_keyboard,
    trade_row_back_keyboard, trade_row_keyboard,
)


STAT_FIELDS = {
    'Зелье силы': 'strength',
    'Зелье ловкости': 'agility',
    'Зелье выносливости': 'endurance',
    'Зелье концентрации': 'concentration',
}

STAT_NAMES = {
    'strength': 'Сила', 'agility': 'Ловкость', 'endurance': 'Выносливость',
    'concentration': 'Концентрация',
}

CITY_TEXT = 'Ты на площади Города Под Шпилем — последнего оплота Восходящих.'
TRADE_ROW_TEXT = (
    'Торговый ряд. Из кузницы доносится звон стали, а из дверей печи — запах трав и жара. '
    'Выбери, куда зайти.'
)
SECT_QUARTER_TEXT = (
    'Квартал сект. За резными воротами гудят полы для медитации, звенят мечи и шелестят свитки. '
    'Выбери, куда зайти.'
)


@bot.on.message(text='В город')
async def back_to_city_handler(message: Message) -> None:
    if await blocked_while_dead(message):
        return
    if await blocked_while_battling(message):
        return
    await message.answer(
        CITY_TEXT,
        keyboard=city_keyboard(), attachment=location_attachment('city'),
    )


@bot.on.message(text=['Торговый ряд', 'В Торговый ряд'])
async def trade_row_handler(message: Message) -> None:
    if await blocked(message):
        return
    await message.answer(
        TRADE_ROW_TEXT,
        keyboard=trade_row_keyboard(), attachment=location_attachment('trade_row'),
    )


@bot.on.message(text=['Квартал сект', 'В Квартал сект'])
async def sect_quarter_handler(message: Message) -> None:
    if await blocked(message):
        return
    await message.answer(
        SECT_QUARTER_TEXT,
        keyboard=sect_quarter_keyboard(), attachment=location_attachment('sect_quarter'),
    )


@bot.on.message(text=['Трактир', 'Таверна'])
async def tavern_handler(message: Message) -> None:
    if await blocked(message):
        return
    view = await economy.get_tavern_view(message.from_id)
    await message.answer(
        _tavern_text(view),
        keyboard=tavern_keyboard(), attachment=location_attachment('tavern'),
    )


def _tavern_text(view: economy.TavernView) -> str:
    player = view.player
    shown_hp = min(player.hp, view.max_hp)
    lines = [
        '🍲 Трактир «Пьяный Феникс»',
        f'🪙 Золото: {player.gold} · ❤️ HP: {shown_hp}/{view.max_hp} · 🍖 Сытость: {player.satiety}%',
        '',
    ]
    if view.active_buff is not None:
        buff = view.active_buff
        lines.append(
            f'✨ Действует: {buff.name} — {buff.stat_label} +{buff.bonus}. '
            f'Осталось {format_duration(buff.remaining_seconds)}.'
        )
    else:
        lines.append('✨ Активного пищевого бонуса нет.')
    if view.cooldown_seconds:
        lines.append(f'⏳ Следующее особое блюдо доступно через {format_duration(view.cooldown_seconds)}.')
    else:
        lines.append('Особые блюда можно заказывать.')
    lines += ['', 'Меню:']
    for offer in FOOD_OFFERS:
        if offer.special:
            lines.append(f'• {offer.name} — {offer.price} 🪙 · {STAT_LABELS[offer.stat]} +{offer.bonus} на 90 минут')
        else:
            lines.append(f'• {offer.name} — {offer.price} 🪙 · без бонуса')
    lines += [
        '',
        'Любая еда восстанавливает сытость и HP до полного.',
        'Кулдаун 90 минут действует только на особые блюда. Простое можно есть без кулдауна, пока ты не сыт до предела.',
        'Смерть снимает бафф, но не кулдаун.',
    ]
    return '\n'.join(lines)


@bot.on.message(text=[offer.name for offer in FOOD_OFFERS] + ['Поесть'])
async def eat_handler(message: Message) -> None:
    if await blocked(message):
        return
    offer = FOOD_BY_NAME.get(message.text) or FOOD_BY_KEY['simple_meal']
    result = await economy.eat_food(message.from_id, offer.key)
    if result.status == EatStatus.OK:
        text = f'Ты съел «{offer.name}».'
        if result.healed:
            text += f'\n❤️ Восстановлено HP: {result.healed}.'
        else:
            text += '\n❤️ HP уже было полным.'
        text += '\n🍖 Сытость: 100%.'
        if result.buff is not None:
            text += f'\n✨ {result.buff.name}: {result.buff.stat_label} +{result.buff.bonus} на 90 минут.'
    elif result.status == EatStatus.FULL:
        text = 'Ты уже сыт до предела. Простое блюдо не поместится; если нужен пищевой бонус, выбери особое блюдо.'
    elif result.status == EatStatus.NO_GOLD:
        text = f'Не хватает золота: «{offer.name}» стоит {offer.price} 🪙.'
    elif result.status == EatStatus.COOLDOWN:
        text = (
            f'⏳ Особые блюда ещё на перерыве. Осталось {format_duration(result.cooldown_seconds)}. '
            'Простое блюдо по-прежнему доступно, если ты не сыт.'
        )
    else:
        text = 'Такого блюда в Трактире нет.'
    view = await economy.get_tavern_view(message.from_id)
    await message.answer(text + '\n\n' + _tavern_text(view), keyboard=tavern_keyboard())


@bot.on.message(text='Персонаж')
async def character_legacy_button_handler(message: Message) -> None:
    '''Fallback для старых сообщений с текстовой кнопкой «Персонаж».'''
    await message.answer(
        f'Персонаж открывается в VK Mini App: {MINI_APP_URL}',
        keyboard=character_app_keyboard(),
    )


async def _send_shop(message: Message) -> None:
    player = await players.get_or_create_player(message.from_id)
    offers = await shop.get_shop_offers(message.from_id)
    lines = [
        '🏪 Лавка торговца. За прилавком ждёт торговец в тёмно-синем халате.',
        f'🪙 Золото: {player.gold}',
        '',
        'Товары:',
    ]
    lines += [f'• {offer.name} — {offer.price} 🪙 (в сумке: {offer.owned})' for offer in offers]
    lines += ['', 'Здесь же можно продать вещи из инвентаря.']
    await message.answer(
        '\n'.join(lines),
        keyboard=shop_keyboard([offer.name for offer in offers]),
        attachment=location_attachment('merchant_shop'),
    )


@bot.on.message(text=['Лавка торговца', 'Назад к прилавку'])
async def merchant_shop_handler(message: Message) -> None:
    if await blocked(message):
        return
    await _send_shop(message)


async def _is_shop_buy_command(message: Message) -> bool:
    if not message.text or not message.text.startswith('Купить '):
        return False
    # Команды Павильона тоже начинаются с «Купить », но это не товары Лавки.
    return not message.text.startswith((PAVILION_BOOK_BUY_PREFIX, PAVILION_CULTIVATION_BUY_PREFIX))


@bot.on.message(func=_is_shop_buy_command)
async def shop_buy_handler(message: Message) -> None:
    if await blocked(message):
        return
    name = message.text[len('Купить '):]
    offers = await shop.get_shop_offers(message.from_id)
    offer = next((offer for offer in offers if offer.name == name), None)
    if offer is None:
        await message.answer('Такого товара в лавке нет.', keyboard=shop_keyboard([o.name for o in offers]))
        return
    result = await shop.buy_item(message.from_id, offer.item_id)
    if result.status == ShopStatus.OK:
        text = f'Куплено: {result.item_name} за {result.price} 🪙.\n🪙 Осталось: {result.player.gold}.'
    elif result.status == ShopStatus.NOT_ENOUGH_GOLD:
        text = f'Не хватает золота: нужно {result.price} 🪙.'
    elif result.status == ShopStatus.INVENTORY_FULL:
        text = 'Пространственное кольцо заполнено — товар не поместился.'
    else:
        text = 'Товар не найден.'
    await message.answer(text, keyboard=shop_keyboard([o.name for o in offers]))


@bot.on.message(text='Продать предметы')
async def shop_sell_menu_handler(message: Message) -> None:
    if await blocked(message):
        return
    offers = await shop.get_sell_offers(message.from_id)
    if not offers:
        await message.answer(
            'В инвентаре нет предметов для продажи.',
            keyboard=shop_keyboard([o.name for o in await shop.get_shop_offers(message.from_id)]),
        )
        return
    lines = ['💰 Что продать? Цена за 1 шт.:']
    lines += [f'• {offer.name} ×{offer.quantity} — {offer.price} 🪙' for offer in offers]
    await message.answer(
        '\n'.join(lines),
        keyboard=shop_sell_keyboard([offer.name for offer in offers]),
        attachment=location_attachment('merchant_shop'),
    )


async def _is_shop_sell_command(message: Message) -> bool:
    return bool(message.text and message.text.startswith('Продать: '))


@bot.on.message(func=_is_shop_sell_command)
async def shop_sell_handler(message: Message) -> None:
    if await blocked(message):
        return
    name = message.text[len('Продать: '):]
    offers = await shop.get_sell_offers(message.from_id)
    offer = next((offer for offer in offers if offer.name == name), None)
    if offer is None:
        await message.answer('Такого предмета в инвентаре нет.')
        return
    result = await shop.sell_item(message.from_id, offer.item_id)
    if result.status == ShopStatus.OK:
        text = f'Продано: {result.item_name} за {result.price} 🪙.\n🪙 В кошельке: {result.player.gold}.'
    elif result.status == ShopStatus.NOT_IN_INVENTORY:
        text = 'Этого предмета уже нет в инвентаре.'
    else:
        text = 'Не удалось продать предмет.'
    await message.answer(
        text,
        keyboard=shop_keyboard([o.name for o in await shop.get_shop_offers(message.from_id)]),
    )


def _alchemy_text(player, cores: int) -> str:
    def price(purchases: int) -> str:
        reputation, gold = economy.stat_potion_prices(purchases)
        return f'{reputation} ⭐ + {gold} 🪙'

    return (
        '⚗️ Зал алхимии.\n'
        'У дальней стены пылает печь, а на полках теснятся склянки с зельями.\n\n'
        'Зелья характеристик за репутацию и золото:\n'
        f'⭐ Репутация: {player.reputation} · 🪙 Золото: {player.gold}\n'
        f'🧪 Зелье силы — {price(player.strength_purchases)}\n'
        f'🧪 Зелье ловкости — {price(player.agility_purchases)}\n'
        f'🧪 Зелье выносливости — {price(player.endurance_purchases)}\n'
        f'🧪 Зелье концентрации — {price(player.concentration_purchases)}\n\n'
        '🔥 Алхимическая печь.\n'
        f'🧿 Ядер зверя: {cores}\n'
        f'Переплавка: {alchemy.SMELT_CORE_COST} ядер → {round(alchemy.SMELT_SUCCESS_CHANCE * 100)}% шанс Небесного ядра.\n'
        'При неудаче 10 ядер сгорят, 40 вернутся.'
    )


@bot.on.message(text=['Зал алхимии', 'Алхимическая печь'])
async def alchemy_hall_handler(message: Message) -> None:
    if await blocked(message):
        return
    player = await players.get_or_create_player(message.from_id)
    cores = await alchemy.get_beast_core_count(message.from_id)
    await message.answer(
        _alchemy_text(player, cores),
        keyboard=alchemy_keyboard(cores >= alchemy.SMELT_CORE_COST),
        attachment=location_attachment('alchemy_furnace'),
    )


@bot.on.message(text='Переплавить 50 ядер')
async def smelt_beast_cores_handler(message: Message) -> None:
    if await blocked(message):
        return
    result = await alchemy.smelt_beast_cores(message.from_id)
    if result.status == SmeltStatus.OK and result.success:
        text = (
            '🔥 Печь гудит и выпускает облако зелёного дыма. В тигле вспыхивает Небесное ядро!\n'
            f'Осталось Ядер зверя: {result.remaining_cores}.'
        )
    elif result.status == SmeltStatus.OK:
        text = (
            '🔥 Печь гаснет. Ты потерял 10 Ядер зверя, ещё 40 вернулись в сумку.\n'
            f'Осталось: {result.remaining_cores}.'
        )
    elif result.status == SmeltStatus.NOT_ENOUGH_CORES:
        text = f'🔥 В горне мало жара: нужно {alchemy.SMELT_CORE_COST} Ядер зверя. У тебя — {result.remaining_cores}.'
    elif result.status == SmeltStatus.INVENTORY_FULL:
        text = '🔥 Пространственное кольцо заполнено. Освободи место для Небесного ядра.'
    else:
        text = '🔥 Печь молчит: рецепт недоступен.'
    await message.answer(
        text + '\n\n' + _alchemy_text(result.player, result.remaining_cores),
        keyboard=alchemy_keyboard(result.remaining_cores >= alchemy.SMELT_CORE_COST),
    )


@bot.on.message(text='Кузница')
async def forge_preview_handler(message: Message) -> None:
    if await blocked(message):
        return
    await message.answer(
        '⚒️ Кузница.\nУ жаркого горна кузнец перебирает молоты. Скоро здесь можно будет заточить оружие.',
        keyboard=trade_row_back_keyboard(),
        attachment=location_attachment('forge'),
    )


PAVILION_CATEGORY_BY_TITLE = {
    category.title: key for key, category in pavilion.TECHNIQUE_CATEGORIES.items()
}
CULTIVATION_CATEGORY_TITLE = 'Техники культивации'
BOOK_BUTTON_PREFIX = 'Книга техники: '


def _book_button_name(name: str) -> str:
    '''Короткое имя книги для кнопки VK (лимит подписи — 40 символов).'''
    return name.removeprefix(BOOK_BUTTON_PREFIX)


def _pavilion_home_text(view: pavilion.PavilionView) -> str:
    lines = [
        '📜 Павильон техник. Мастер Сюань-цзы раскладывает свитки с печатями сект.',
        f'🪙 Золото: {view.gold}   🧿 Ядра зверя: {view.cores}',
        '',
        'Выбери путь:',
    ]
    for category in pavilion.TECHNIQUE_CATEGORIES.values():
        lines.append(f'• {category.title} — {category.description}')
    lines.append(f'• {CULTIVATION_CATEGORY_TITLE} — редкие пути, доступные с 10-й ступени.')
    return '\n'.join(lines)


def _pavilion_category_text(view: pavilion.PavilionView, category_key: str) -> str:
    category = pavilion.TECHNIQUE_CATEGORIES[category_key]
    lines = [
        f'📜 {category.title}',
        category.description,
        f'🪙 Золото: {view.gold}   🧿 Ядра зверя: {view.cores}',
        '',
    ]
    for offer in view.offers:
        lines.append(
            f'📕 {offer.name} — {offer.gold_price} 🪙 + {offer.core_price} 🧿 '
            f'(в кольце: {offer.owned})'
        )
        lines.append(f'   {offer.description}')
    lines += [
        '',
        'Для покупки нужны золото и Ядра зверя одновременно.',
        'Книга попадёт в Пространственное кольцо; вставить её в слот можно в VK Mini App.',
    ]
    return '\n'.join(lines)


async def _send_pavilion_home(message: Message) -> None:
    view = await pavilion.get_pavilion_view(message.from_id)
    titles = [category.title for category in pavilion.TECHNIQUE_CATEGORIES.values()]
    titles.append(CULTIVATION_CATEGORY_TITLE)
    await message.answer(
        _pavilion_home_text(view),
        keyboard=pavilion_home_keyboard(titles),
        attachment=location_attachment('technique_pavilion'),
    )


@bot.on.message(text='Павильон техник')
async def technique_pavilion_handler(message: Message) -> None:
    if await blocked(message):
        return
    await _send_pavilion_home(message)


async def _is_pavilion_category(message: Message) -> bool:
    return message.text in PAVILION_CATEGORY_BY_TITLE


@bot.on.message(func=_is_pavilion_category)
async def pavilion_category_handler(message: Message) -> None:
    if await blocked(message):
        return
    category_key = PAVILION_CATEGORY_BY_TITLE[message.text]
    view = await pavilion.get_pavilion_view(message.from_id, category_key)
    await message.answer(
        _pavilion_category_text(view, category_key),
        keyboard=pavilion_category_keyboard([_book_button_name(offer.name) for offer in view.offers]),
    )


@bot.on.message(text='Назад в Павильон')
async def pavilion_home_handler(message: Message) -> None:
    if await blocked(message):
        return
    await _send_pavilion_home(message)


def _cultivation_category_text(view: pavilion.CultivationView) -> str:
    lines = [
        '📜 Техники культивации.',
        'Редкие пути, меняющие рост характеристик ценой других возможностей.',
        f'🪙 Золото: {view.gold}   🧿 Ядра зверя: {view.cores}',
        f'⭐ Репутация: {view.reputation}',
        f'🔒 Для покупки и ношения нужна 10-я ступень. Твоя ступень: {view.level}.',
        '',
    ]
    for offer in view.offers:
        if offer.locked:
            price = f'🔒 нужна {offer.required_level}-я ступень'
        else:
            price = f'{offer.gold_price} 🪙 + {offer.core_price} 🧿 + {offer.reputation_price} ⭐'
        owned = f' (в кольце: {offer.owned})' if offer.owned else ''
        lines.append(f'🌀 {offer.name} — {price}{owned}')
        lines.append(f'   {offer.description}')
    lines += [
        '',
        'Цена списывает золото, Ядра зверя и репутацию одновременно.',
        'Купленная техника попадёт в Пространственное кольцо — надень её в слот «Культивация» в VK Mini App.',
    ]
    return '\n'.join(lines)


@bot.on.message(text=CULTIVATION_CATEGORY_TITLE)
async def cultivation_category_handler(message: Message) -> None:
    if await blocked(message):
        return
    view = await pavilion.get_cultivation_view(message.from_id)
    await message.answer(
        _cultivation_category_text(view),
        keyboard=pavilion_cultivation_keyboard([offer.name for offer in view.offers]),
    )


def _is_cultivation_buy_command(message: Message) -> bool:
    return bool(message.text and message.text.startswith(PAVILION_CULTIVATION_BUY_PREFIX))


@bot.on.message(func=_is_cultivation_buy_command)
async def pavilion_buy_cultivation_handler(message: Message) -> None:
    if await blocked(message):
        return
    name = message.text[len(PAVILION_CULTIVATION_BUY_PREFIX):]
    view = await pavilion.get_cultivation_view(message.from_id)
    offer = next((offer for offer in view.offers if offer.name == name), None)
    if offer is None:
        await message.answer('Такой техники в Павильоне уже нет.')
        return
    result = await pavilion.buy_cultivation_technique(message.from_id, offer.item_id)
    if result.status == PavilionStatus.OK:
        text = (
            f'📜 Техника «{result.item_name}» твоя.\n'
            f'Списано: {result.gold_price} 🪙, {result.core_price} 🧿 и {result.reputation_price} ⭐.\n'
            f'Осталось: 🪙 {result.player.gold} · 🧿 {result.remaining_cores} · ⭐ {result.player.reputation}.\n\n'
            'Открой «Персонаж» в VK Mini App и перетащи технику в слот «Культивация».'
        )
    elif result.status == PavilionStatus.LEVEL_TOO_LOW:
        text = f'Эта техника доступна с {result.required_level}-й ступени.'
    elif result.status == PavilionStatus.NOT_ENOUGH_GOLD:
        text = f'Не хватает золота: нужно {result.gold_price} 🪙.'
    elif result.status == PavilionStatus.NOT_ENOUGH_CORES:
        text = f'Не хватает Ядер зверя: нужно {result.core_price} 🧿.'
    elif result.status == PavilionStatus.NOT_ENOUGH_REPUTATION:
        text = f'Не хватает репутации: нужно {result.reputation_price} ⭐.'
    elif result.status == PavilionStatus.INVENTORY_FULL:
        text = 'Пространственное кольцо заполнено — освободи ячейку.'
    else:
        text = 'Эта техника больше не продаётся.'
    view = await pavilion.get_cultivation_view(message.from_id)
    await message.answer(
        text + '\n\n' + _cultivation_category_text(view),
        keyboard=pavilion_cultivation_keyboard([offer.name for offer in view.offers]),
    )


def _is_pavilion_book_command(message: Message) -> bool:
    return bool(message.text and message.text.startswith(PAVILION_BOOK_BUY_PREFIX))


async def _buy_pavilion_technique(message: Message) -> None:
    if await blocked(message):
        return
    name = message.text[len(PAVILION_BOOK_BUY_PREFIX):]
    all_view = await pavilion.get_pavilion_view(message.from_id)
    offer = next((
        offer for offer in all_view.offers
        if offer.name == name or _book_button_name(offer.name) == name
    ), None)
    if offer is None:
        titles = [category.title for category in pavilion.TECHNIQUE_CATEGORIES.values()]
        titles.append(CULTIVATION_CATEGORY_TITLE)
        await message.answer('Такой техники в Павильоне уже нет.', keyboard=pavilion_home_keyboard(titles))
        return
    result = await pavilion.buy_technique(message.from_id, offer.item_id)
    if result.status == PavilionStatus.OK:
        text = (
            f'📕 Куплена книга «{result.item_name}».\n'
            f'Списано: {result.gold_price} 🪙 и {result.core_price} 🧿.\n'
            f'Осталось: 🪙 {result.player.gold} · 🧿 {result.remaining_cores}.'
        )
        text += '\n\nОткрой «Персонаж» в VK Mini App, чтобы вставить технику в слот.'
    elif result.status == PavilionStatus.NOT_ENOUGH_GOLD:
        text = f'Не хватает золота: нужно {result.gold_price} 🪙 (и {result.core_price} 🧿).'
    elif result.status == PavilionStatus.NOT_ENOUGH_CORES:
        text = f'Не хватает Ядер зверя: нужно {result.core_price} 🧿 (и {result.gold_price} 🪙).'
    elif result.status == PavilionStatus.INVENTORY_FULL:
        text = 'Пространственное кольцо заполнено — книге негде лечь.'
    else:
        text = 'Эта техника больше не продаётся.'
    view = await pavilion.get_pavilion_view(message.from_id, offer.category)
    await message.answer(
        text + '\n\n' + _pavilion_category_text(view, offer.category),
        keyboard=pavilion_category_keyboard([_book_button_name(offer.name) for offer in view.offers]),
    )


@bot.on.message(func=_is_pavilion_book_command)
async def pavilion_buy_book_handler(message: Message) -> None:
    await _buy_pavilion_technique(message)


def _guild_text(view: economy.GuildView) -> str:
    player = view.player
    capacity = ring_capacity(player)
    return (
        'Ты в Зале Секты Небесной Лестницы.\n'
        f'🪙 Золото: {player.gold}\n\n'
        f'🌀 Пространственное кольцо: {capacity} ячеек.\n'
        f'Расширение до {capacity + RING_UPGRADE_CAPACITY_BONUS} ячеек — '
        f'{next_ring_upgrade_price(player)} 🪙.\n\n'
        f'⚔️ Активные слоты: {view.active_slots} / {MAX_ACTIVE_SKILL_SLOTS}\n'
        f'🛡️ Пассивные слоты: {view.passive_slots}\n\n'
        'Открыть или расширить слоты техник можно в разделе «Слоты техник».'
    )


def _skill_slots_text(view: economy.GuildView) -> str:
    if view.active_slots >= MAX_ACTIVE_SKILL_SLOTS:
        active_line = 'Все три активных слота открыты.'
    elif view.active_slots >= PURCHASABLE_ACTIVE_SKILL_SLOTS:
        active_line = 'Второй слот открыт; третий пока недоступен.'
    else:
        active_line = f'Второй слот активного навыка — {ACTIVE_SKILL_SLOT_PRICE} 🪙.'
    return (
        '⚔️ Слоты техник.\n'
        'Новые ячейки остаются с тобой навсегда.\n\n'
        f'Активные слоты: {view.active_slots} / {MAX_ACTIVE_SKILL_SLOTS}.\n'
        f'{active_line}\n\n'
        f'🛡️ Пассивные слоты: {view.passive_slots}.\n'
        f'Следующий пассивный слот — {view.next_passive_slot_price} 🪙 (без лимита).\n\n'
        'После покупки новый слот сразу появится в VK Mini App.'
    )


GUILD_MENU_TEXTS = ['Зал Секты', 'Гильдия', 'Назад в Зал Секты']


@bot.on.message(text=GUILD_MENU_TEXTS)
async def guild_handler(message: Message) -> None:
    if await blocked(message):
        return
    view = await economy.get_guild_view(message.from_id)
    await message.answer(
        _guild_text(view), keyboard=guild_keyboard(), attachment=location_attachment('guild'),
    )


@bot.on.message(text='Слоты техник')
async def skill_slots_handler(message: Message) -> None:
    if await blocked(message):
        return
    view = await economy.get_guild_view(message.from_id)
    await message.answer(
        _skill_slots_text(view),
        keyboard=skill_slots_keyboard(view.active_slots < PURCHASABLE_ACTIVE_SKILL_SLOTS),
        attachment=location_attachment('guild'),
    )


@bot.on.message(text=['Зелье силы', 'Зелье ловкости', 'Зелье выносливости', 'Зелье концентрации'])
async def buy_stat_handler(message: Message) -> None:
    if await blocked(message):
        return
    stat_field = STAT_FIELDS[message.text]
    result = await economy.buy_stat(message.from_id, stat_field)
    player = result.player
    if result.status == BuyStatus.NO_REPUTATION:
        text = f'Не хватает репутации: нужно {result.reputation_price} ⭐.'
    elif result.status == BuyStatus.NO_GOLD:
        text = f'Не хватает золота: доплата стоит {result.gold_price} 🪙.'
    else:
        text = (
            f'Ты выпил зелье. {STAT_NAMES[stat_field]} +1.\n'
            f'⭐ Осталось: {player.reputation} · 🪙 Осталось: {player.gold}'
        )
    cores = await alchemy.get_beast_core_count(message.from_id)
    await message.answer(
        text + '\n\n' + _alchemy_text(player, cores),
        keyboard=alchemy_keyboard(cores >= alchemy.SMELT_CORE_COST),
    )


@bot.on.message(text='Расширить кольцо')
async def buy_ring_upgrade_handler(message: Message) -> None:
    if await blocked(message):
        return
    result = await economy.buy_ring_upgrade(message.from_id)
    if result.status == RingUpgradeStatus.OK:
        text = (
            f'🌀 Пространственное кольцо расширено: {result.old_capacity} → {result.new_capacity} ячеек.\n'
            f'🪙 Списано: {result.price}.\n🪙 Осталось: {result.player.gold}.'
        )
    else:
        text = f'Не хватает золота: расширение стоит {result.price} 🪙.'
    view = await economy.get_guild_view(message.from_id)
    await message.answer(
        text + '\n\n' + _guild_text(view), keyboard=guild_keyboard(),
    )


@bot.on.message(text='Открыть второй слот')
async def buy_active_skill_slot_handler(message: Message) -> None:
    if await blocked(message):
        return
    result = await economy.buy_active_skill_slot(message.from_id)
    if result.status == SkillSlotStatus.OK:
        text = (
            '⚔️ Открыт второй слот активного навыка.\n'
            f'🪙 Списано: {result.price}.\n🪙 Осталось: {result.player.gold}.\n'
            'Новый слот уже доступен в VK Mini App. Третий слот пока недоступен.'
        )
    elif result.status == SkillSlotStatus.ACTIVE_SLOT_ALREADY_OPEN:
        text = 'Второй слот активного навыка уже открыт. Третий пока недоступен.'
    else:
        text = f'Не хватает золота: второй слот стоит {result.price} 🪙.'
    view = await economy.get_guild_view(message.from_id)
    await message.answer(
        text + '\n\n' + _skill_slots_text(view),
        keyboard=skill_slots_keyboard(view.active_slots < PURCHASABLE_ACTIVE_SKILL_SLOTS),
    )


@bot.on.message(text='Добавить пассивный слот')
async def buy_passive_skill_slot_handler(message: Message) -> None:
    if await blocked(message):
        return
    result = await economy.buy_passive_skill_slot(message.from_id)
    if result.status == SkillSlotStatus.OK:
        text = (
            '🛡️ Открыт новый пассивный слот.\n'
            f'🪙 Списано: {result.price}.\n🪙 Осталось: {result.player.gold}.\n'
            'Новый слот уже доступен в VK Mini App.'
        )
    else:
        text = f'Не хватает золота: следующий пассивный слот стоит {result.price} 🪙.'
    view = await economy.get_guild_view(message.from_id)
    await message.answer(
        text + '\n\n' + _skill_slots_text(view),
        keyboard=skill_slots_keyboard(view.active_slots < PURCHASABLE_ACTIVE_SKILL_SLOTS),
    )


@bot.on.message(text=['Алтарь Предков', 'Часовня'])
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
