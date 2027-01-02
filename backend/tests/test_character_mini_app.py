import asyncio
import json
from types import SimpleNamespace

from app.adapters.vkbot.handlers import city
from app.adapters.vkbot.keyboards import (
    MINI_APP_ID, MINI_APP_URL, ascent_offer_keyboard, character_app_keyboard,
    city_keyboard, death_keyboard, event_mode_keyboard, floor_keyboard,
)


def _buttons(raw_keyboard: str) -> list[dict]:
    payload = json.loads(raw_keyboard)
    return [button for row in payload['buttons'] for button in row]


def _character_buttons(raw_keyboard: str) -> list[dict]:
    return [button for button in _buttons(raw_keyboard) if button['action'].get('label') == 'Персонаж']


def test_every_character_button_opens_vk_mini_app():
    player = SimpleNamespace(current_floor=2, max_floor=3)
    keyboards = {
        'city': city_keyboard(),
        'floor': floor_keyboard(player),
        'ascent_offer': ascent_offer_keyboard(),
        'event_mode': event_mode_keyboard(),
        'death': death_keyboard(),
    }

    assert MINI_APP_ID == 55012001
    assert MINI_APP_URL == 'https://vk.com/app55012001'
    for name, raw_keyboard in keyboards.items():
        character_buttons = _character_buttons(raw_keyboard)
        assert len(character_buttons) == 1, name
        action = character_buttons[0]['action']
        assert action == {'app_id': MINI_APP_ID, 'label': 'Персонаж', 'type': 'open_app'}, name
        assert not any(button['action']['type'] == 'text' for button in character_buttons), name


def test_legacy_character_text_replies_with_open_app_button_instead_of_soon_placeholder():
    class FakeMessage:
        def __init__(self) -> None:
            self.replies: list[tuple[str, str | None]] = []

        async def answer(self, text: str, keyboard: str | None = None, **kwargs) -> None:
            self.replies.append((text, keyboard))

    message = FakeMessage()
    asyncio.run(city.character_legacy_button_handler(message))

    assert len(message.replies) == 1
    text, keyboard = message.replies[0]
    assert MINI_APP_URL in text
    assert 'скоро' not in text.lower()
    assert keyboard is not None
    character_buttons = _character_buttons(keyboard)
    assert len(character_buttons) == 1
    assert character_buttons[0]['action'] == {
        'app_id': MINI_APP_ID,
        'label': 'Персонаж',
        'type': 'open_app',
    }
    assert keyboard == character_app_keyboard()
