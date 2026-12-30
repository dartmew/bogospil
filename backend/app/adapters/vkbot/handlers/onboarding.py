from vkbottle.bot import Message

from app.application import players
from app.adapters.vkbot.art import location_attachment
from app.adapters.vkbot.bot import bot
from app.adapters.vkbot.keyboards import adventure_keyboard, city_keyboard
from app.seed import BOOK_TITLE_PREFIX


WELCOME_TEXT = (
    '⚔️ Добро пожаловать в «Башню Сокровенных Небес: Восхождение»!\n\n'
    'Ты — Восходящий. Под ногами — Город Под Шпилем, последний оплот людей. '
    'Над головой — бесконечная Башня Сокровенных Небес, где каждый этаж стережёт свой Хранитель.\n'
    'Говорят, на вершине исполняются желания. Правда, боги что-то давно не выходили на связь.\n\n'
    'В Пространственном кольце тебя ждёт стартовый набор:\n'
    '🗡️ Деревянный меч\n'
    '🧪 Зелье лечения ×2\n'
    f'📕 {BOOK_TITLE_PREFIX}Мощный удар\n\n'
    'Жми «К приключениям», чтобы войти в игру. И береги меч — он тебе ещё пригодится.'
)


@bot.on.message(text=['Начать', '/start'])
async def start_handler(message: Message) -> None:
    if await players.get_player(message.from_id) is None:
        await players.get_or_create_player(message.from_id)
        await message.answer(WELCOME_TEXT, keyboard=adventure_keyboard(), attachment=location_attachment('city'))
    else:
        await message.answer(
            'Ты в Городе Под Шпилем — последнем оплоте людей у подножия Башни.',
            keyboard=city_keyboard(), attachment=location_attachment('city'),
        )


@bot.on.message(text='К приключениям')
async def to_adventure_handler(message: Message) -> None:
    await players.get_or_create_player(message.from_id)
    await message.answer(
        'Ты в Городе Под Шпилем — последнем оплоте людей у подножия Башни.',
        keyboard=city_keyboard(), attachment=location_attachment('city'),
    )
