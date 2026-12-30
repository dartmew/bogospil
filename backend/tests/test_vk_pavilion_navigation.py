import asyncio
import json
from types import SimpleNamespace

from app.adapters.vkbot.handlers import city
from app.adapters.vkbot.keyboards import (
    PAVILION_BOOK_BUY_PREFIX, pavilion_category_keyboard, pavilion_cultivation_keyboard,
)
from app.application import pavilion
from app.application.cultivation import CULTIVATION_PRICES
from app.seed import BOOK_TITLE_PREFIX, ITEMS, SKILLS


SKILL_BY_KEY = {skill['key']: skill for skill in SKILLS}


def _short_book_names(category):
    return [
        city._book_button_name(BOOK_TITLE_PREFIX + SKILL_BY_KEY[key]['name'])
        for key in category.keys
    ]


def test_every_pavilion_book_button_fits_vk_keyboard_limits():
    for category in pavilion.TECHNIQUE_CATEGORIES.values():
        names = _short_book_names(category)
        payload = json.loads(pavilion_category_keyboard(names))
        labels = [button['action']['label'] for row in payload['buttons'] for button in row]
        assert all(len(label) <= 40 for label in labels), (category.title, labels)
        assert len(payload['buttons']) <= 10
        assert sum(label.startswith(PAVILION_BOOK_BUY_PREFIX) for label in labels) == len(names)
        assert f'Купить книгу: {names[0]}' in labels
        assert not any(label.startswith(('Купить за золото:', 'Купить за ядра:')) for label in labels)
        assert all(BOOK_TITLE_PREFIX not in label for label in labels)


def test_cultivation_buy_buttons_fit_vk_keyboard_limits():
    names = [row['name'] for row in ITEMS if row['type'] == 'cultivation_technique']
    assert len(CULTIVATION_PRICES) == len(names)
    payload = json.loads(pavilion_cultivation_keyboard(names))
    labels = [button['action']['label'] for row in payload['buttons'] for button in row]
    assert all(len(label) <= 40 for label in labels), labels
    assert 'Назад в Павильон' in labels
    assert 'В Квартал сект' in labels
    assert len(payload['buttons']) <= 10


def test_shop_buy_handler_does_not_capture_pavilion_purchase_commands():
    pavilion_texts = [
        'Купить книгу: Мощный удар',
        'Купить технику: Небесный клинок',
    ]
    for text in pavilion_texts:
        assert asyncio.run(city._is_shop_buy_command(SimpleNamespace(text=text))) is False
    assert asyncio.run(city._is_shop_buy_command(SimpleNamespace(text='Купить Зелье лечения'))) is True


def test_all_pavilion_category_titles_are_recognized():
    titles = [category.title for category in pavilion.TECHNIQUE_CATEGORIES.values()]
    for title in titles:
        assert asyncio.run(city._is_pavilion_category(SimpleNamespace(text=title))) is True
        assert title in city.PAVILION_CATEGORY_BY_TITLE
    assert city._is_pavilion_book_command(SimpleNamespace(text='Купить книгу: Мощный удар')) is True
    assert city._is_cultivation_buy_command(SimpleNamespace(text='Купить технику: Небесный клинок')) is True
