from vkbottle.bot import Message

from app.application import players
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.keyboards import adventure_keyboard, city_keyboard


WELCOME_TEXT = (
    '⚔️ Добро пожаловать в «Богошпиль: Восхождение»!\n\n'
    'Ты — Восходящий. Под ногами — Город, последний оплот людей. '
    'Над головой — бесконечная Башня Богов, где каждый этаж стережёт свой Хранитель.\n'
    'Говорят, на вершине исполняются желания. Правда, боги что-то давно не выходили на связь.\n\n'
    'В рюкзаке тебя ждёт стартовый набор:\n'
    '🗡️ Меч новобранца\n'
    '🧪 Зелье лечения ×2\n'
    '📕 Книга «Сильный удар»\n\n'
    'Жми «К приключениям», чтобы войти в игру. И береги меч — он тебе ещё пригодится.'
)


@bot.on.message(text=['Начать', '/start'])
async def start_handler(message: Message) -> None:
    if await players.get_player(message.from_id) is None:
        await players.get_or_create_player(message.from_id)
        await message.answer(WELCOME_TEXT, keyboard=adventure_keyboard())
    else:
        await message.answer('Ты в Городе — последнем оплоте людей у подножия Башни.', keyboard=city_keyboard())


@bot.on.message(text='К приключениям')
async def to_adventure_handler(message: Message) -> None:
    await players.get_or_create_player(message.from_id)
    await message.answer('Ты в Городе — последнем оплоте людей у подножия Башни.', keyboard=city_keyboard())