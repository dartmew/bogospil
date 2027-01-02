from vkbottle import Callback, Keyboard, KeyboardButtonColor, Text, VKApps

from app.domain.events import ResearchEvent
from app.infrastructure.models import Player


PAVILION_BOOK_BUY_PREFIX = 'Купить книгу: '
PAVILION_CULTIVATION_BUY_PREFIX = 'Купить технику: '
MINI_APP_ID = 55012001
MINI_APP_URL = f'https://vk.com/app{MINI_APP_ID}'


def character_button() -> VKApps:
    '''Кнопка открытия VK Mini App «Персонаж» прямо из чата с ботом.'''
    # owner_id у VK необязателен; vkbottle исключает None из JSON кнопки.
    return VKApps(app_id=MINI_APP_ID, owner_id=None, label='Персонаж')  # type: ignore[arg-type]


def character_app_keyboard() -> str:
    '''Одиночная кнопка Mini App — для ответов на устаревшие текстовые «Персонаж».'''
    return (
        Keyboard(one_time=False, inline=False)
        .add(character_button())
        .get_json()
    )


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
        .add(Text('Трактир'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('Торговый ряд'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('Квартал сект'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(character_button())
        .get_json()
    )


def trade_row_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Лавка торговца'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('Кузница'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('Зал алхимии'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('В город'))
        .get_json()
    )


def sect_quarter_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Зал Секты'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('Павильон техник'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('Алтарь Предков'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('В город'))
        .get_json()
    )


def trade_row_back_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('В Торговый ряд'))
        .get_json()
    )


def sect_quarter_back_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('В Квартал сект'))
        .get_json()
    )


def shop_keyboard(offer_names: list[str]) -> str:
    kb = Keyboard(one_time=False, inline=False)
    for name in offer_names:
        kb.add(Text(f'Купить {name}'), color=KeyboardButtonColor.PRIMARY)
    kb.add(Text('Продать предметы'), color=KeyboardButtonColor.PRIMARY)
    kb.row()
    kb.add(Text('В Торговый ряд'))
    return kb.get_json()


def shop_sell_keyboard(item_names: list[str]) -> str:
    kb = Keyboard(one_time=False, inline=False)
    for index, name in enumerate(item_names[:10]):
        kb.add(Text(f'Продать: {name}'), color=KeyboardButtonColor.PRIMARY)
        if index % 2 == 1:
            kb.row()
    kb.row()
    kb.add(Text('Назад к прилавку'))
    kb.add(Text('В Торговый ряд'))
    return kb.get_json()


def alchemy_keyboard(can_smelt: bool) -> str:
    kb = Keyboard(one_time=False, inline=False)
    kb.add(Text('Зелье силы'), color=KeyboardButtonColor.PRIMARY)
    kb.add(Text('Зелье ловкости'), color=KeyboardButtonColor.PRIMARY)
    kb.row()
    kb.add(Text('Зелье выносливости'), color=KeyboardButtonColor.PRIMARY)
    kb.add(Text('Зелье концентрации'), color=KeyboardButtonColor.PRIMARY)
    kb.row()
    if can_smelt:
        kb.add(Text('Переплавить 50 ядер'), color=KeyboardButtonColor.POSITIVE)
        kb.row()
    kb.add(Text('В Торговый ряд'))
    return kb.get_json()


def pavilion_home_keyboard(category_titles: list[str]) -> str:
    kb = Keyboard(one_time=False, inline=False)
    for title in category_titles:
        kb.add(Text(title), color=KeyboardButtonColor.PRIMARY)
    kb.row()
    kb.add(Text('В Квартал сект'))
    return kb.get_json()


def pavilion_category_keyboard(offer_names: list[str]) -> str:
    kb = Keyboard(one_time=False, inline=False)
    for name in offer_names:
        kb.add(Text(f'{PAVILION_BOOK_BUY_PREFIX}{name}'), color=KeyboardButtonColor.PRIMARY)
        kb.row()
    kb.add(Text('Назад в Павильон'))
    kb.add(Text('В Квартал сект'))
    return kb.get_json()


def pavilion_cultivation_keyboard(offer_names: list[str]) -> str:
    kb = Keyboard(one_time=False, inline=False)
    for name in offer_names:
        kb.add(Text(f'{PAVILION_CULTIVATION_BUY_PREFIX}{name}'), color=KeyboardButtonColor.PRIMARY)
        kb.row()
    kb.add(Text('Назад в Павильон'))
    kb.add(Text('В Квартал сект'))
    return kb.get_json()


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
        .add(character_button())
        .get_json()
    )


def ascent_offer_keyboard() -> str:
    '''Клавиатура предложения подняться после победы над Хранителем.'''
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Подняться'), color=KeyboardButtonColor.POSITIVE)
        .row()
        .add(character_button())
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
        .add(character_button())
        .get_json()
    )


def battle_keyboard(skills: list | None = None, extra_actions: list[str] | None = None) -> str:
    '''Клавиатура боя: навыки, небоевая «Стойка» и действия надетой Печати.'''
    kb = Keyboard(one_time=False, inline=False)
    kb.add(Text('Атаковать'), color=KeyboardButtonColor.POSITIVE)
    kb.add(Text('Зелья'), color=KeyboardButtonColor.PRIMARY)
    for s in (skills or []):
        kb.row()
        kb.add(Text(s.name), color=KeyboardButtonColor.PRIMARY)
    if extra_actions:
        kb.row()
        for action in extra_actions:
            kb.add(Text(action), color=KeyboardButtonColor.PRIMARY)
    if skills or extra_actions:
        kb.row()
    kb.add(Text('Побег'), color=KeyboardButtonColor.NEGATIVE)
    return kb.get_json()


def potions_keyboard(potions: list) -> str:
    kb = Keyboard(inline=True)
    for p in potions:
        label = f'🧪 {p.name}' + (f' ×{p.quantity}' if p.quantity > 1 else '')
        kb.add(Callback(label, payload={'action': 'potion', 'item_id': p.item_id}))
        kb.row()
    kb.add(Callback('Назад', payload={'action': 'back'}))
    return kb.get_json()


def stance_keyboard(options: list[tuple[str, str]]) -> str:
    '''Инлайн-выбор стойки: пары (ключ, название).'''
    kb = Keyboard(inline=True)
    for key, name in options:
        kb.add(Callback(name, payload={'action': 'stance', 'stance': key}))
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
    kb.add(character_button())
    return kb.get_json()


def tavern_keyboard() -> str:
    kb = Keyboard(one_time=False, inline=False)
    kb.add(Text('Простое блюдо'))
    kb.add(Text('Бычье сердце с гарниром'), color=KeyboardButtonColor.PRIMARY)
    kb.row()
    kb.add(Text('Перепелка в горшочке'), color=KeyboardButtonColor.PRIMARY)
    kb.add(Text('Медвежья печень жареная'), color=KeyboardButtonColor.PRIMARY)
    kb.row()
    kb.add(Text('Жареный тофу'), color=KeyboardButtonColor.PRIMARY)
    kb.add(Text('В город'))
    return kb.get_json()


def guild_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Расширить кольцо'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('Слоты техник'), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text('В Квартал сект'))
        .get_json()
    )


def skill_slots_keyboard(can_open_active: bool) -> str:
    kb = Keyboard(one_time=False, inline=False)
    if can_open_active:
        kb.add(Text('Открыть второй слот'), color=KeyboardButtonColor.PRIMARY)
    kb.add(Text('Добавить пассивный слот'), color=KeyboardButtonColor.PRIMARY)
    kb.row()
    kb.add(Text('Назад в Зал Секты'))
    return kb.get_json()


def chapel_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Снять травмы'), color=KeyboardButtonColor.PRIMARY)
        .add(Text('В Квартал сект'))
        .get_json()
    )


def confirm_trauma_keyboard() -> str:
    return (
        Keyboard(one_time=False, inline=False)
        .add(Text('Да'), color=KeyboardButtonColor.POSITIVE)
        .add(Text('Нет'), color=KeyboardButtonColor.NEGATIVE)
        .get_json()
    )
