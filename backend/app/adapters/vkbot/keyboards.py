from vkbottle import Callback, Keyboard, KeyboardButtonColor, Text

from app.domain.events import ResearchEvent
from app.infrastructure.models import Player


def start_keyboard() -> str:
    return (
        Keyboard(one_time=True, inline=False)
        .add(Text('Начать'), color=KeyboardButtonColor.POSITIVE)
        .get_json()
    )


def adventure_keyboard() -> str:
    return (
        Keyboard(one_time=True, inline=False)
        .add(Text('К приключениям'), color=KeyboardButtonColor.POSITIVE)
        .get_json()
    )


def city_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Башня'), color=KeyboardButtonColor.POSITIVE)
        .add(Text('Гильдия'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('Таверна'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('Часовня'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('Персонаж'))
        .get_json()
    )


def floor_keyboard(player: Player) -> str:
    can_go_up = player.current_floor < player.max_floor
    can_go_down = player.current_floor > 1
    up_color = KeyboardButtonColor.PRIMARY if can_go_up else KeyboardButtonColor.NEGATIVE
    down_color = KeyboardButtonColor.PRIMARY if can_go_down else KeyboardButtonColor.NEGATIVE
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Исследовать'), color=KeyboardButtonColor.POSITIVE)
        .row()
        .add(Text('Ниже'), color=down_color)
        .add(Text('Выше'), color=up_color)
        .row()
        .add(Text('Портал'), color=KeyboardButtonColor.POSITIVE)
        .add(Text('Отдых'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('Персонаж'))
        .get_json()
    )


def event_keyboard(event: ResearchEvent) -> str:
    kb = Keyboard(inline=True)
    for i, option in enumerate(event.options):
        kb.add(Callback(option.label, payload={'key': event.key, 'option': i}))
    return kb.get_json()


def event_mode_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Персонаж'))
        .get_json()
    )


def battle_keyboard(skills: list | None = None) -> str:
    '''Клавиатура боя (с кнопками активных навыков).'''
    kb = Keyboard(one_time=False, inline=False)
    kb.add(Text('Атаковать'), color=KeyboardButtonColor.POSITIVE)
    kb.add(Text('Зелья'), color=KeyboardButtonColor.PRIMARY)
    kb.row()
    for s in (skills or []):
        kb.add(Text(s['name']), color=KeyboardButtonColor.PRIMARY)
    if skills:
        kb.row()
    kb.add(Text('Побег'), color=KeyboardButtonColor.NEGATIVE)
    return kb.get_json()


def potions_keyboard(potions: list) -> str:
    kb = Keyboard(inline=True)
    for p in potions:
        label = f'🧪 {p["name"]}' + (f' ×{p["quantity"]}' if p['quantity'] > 1 else '')
        kb.add(Callback(label, payload={'action': 'potion', 'item_id': p['item_id']}))
        kb.row()
    kb.add(Callback('Назад', payload={'action': 'back'}))
    return kb.get_json()


def confirm_flee_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Подтвердить'), color=KeyboardButtonColor.POSITIVE)
        .add(Text('Отмена'), color=KeyboardButtonColor.NEGATIVE)
        .get_json()
    )


def rest_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Прервать отдых'), color=KeyboardButtonColor.NEGATIVE)
        .get_json()
    )


def death_keyboard() -> str:
    kb = Keyboard(inline=False)
    kb.add(Text('Персонаж'))
    return kb.get_json()


def tavern_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Поесть'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('В город'))
        .get_json()
    )


def guild_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Зелье силы'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('Зелье ловкости'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('Зелье выносливости'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('В город'))
        .get_json()
    )


def chapel_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Снять травмы'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('В город'))
        .get_json()
    )


def confirm_trauma_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Да'), color=KeyboardButtonColor.POSITIVE)
        .add(Text('Нет'), color=KeyboardButtonColor.NEGATIVE)
        .get_json()
    )