from dataclasses import dataclass


@dataclass
class EventOption:
    '''Вариант выбора в событии (в боте станет кнопкой клавиатуры).'''
    label: str
    result: str  # 'battle' / 'reward' / 'penalty' / 'nothing' — подсказка для слоя application


class ResearchEvent:
    '''Базовый класс события «Исследовать».'''
    key: str = 'base'
    description: str = ''
    options: tuple[EventOption, ...] = ()

    def __repr__(self) -> str:
        return f'{type(self).__name__}()'


class AttackEvent(ResearchEvent):
    '''Нападение врага.'''
    key = 'attack'
    description = 'Из темноты выскакивает враг!'
    options = (EventOption('Сражаться', 'battle'),)


class ChestEvent(ResearchEvent):
    '''Сундук: пустой или с наградой.'''
    key = 'chest'
    description = 'Ты находишь старый сундук.'
    options = (EventOption('Открыть', 'reward'),)


class ThiefEvent(ResearchEvent):
    '''Плут крадёт золото.'''
    key = 'thief'
    description = 'Мальчишка-плут срывает у тебя кошель!'
    options = (
        EventOption('Догнать', 'reward'),
        EventOption('Отпустить', 'nothing'),
    )


class LabyrinthEvent(ResearchEvent):
    '''Лабиринт: один коридор верный, остальные — ловушки.'''
    key = 'labyrinth'
    description = 'Лабиринт. Три коридора, но верный один.'
    options = (
        EventOption('Левый', 'penalty'),
        EventOption('Средний', 'penalty'),
        EventOption('Правый', 'reward'),
    )


class RuneStoneEvent(ResearchEvent):
    '''Камень рун: найди пару.'''
    key = 'runes'
    description = 'Перед тобой камень с рунами.'
    options = (EventOption('Выбрать руну', 'reward'),)


# Реестр всех событий — для случайного выбора при «Исследовать»
ALL_EVENTS: tuple[type[ResearchEvent], ...] = (
    AttackEvent,
    ChestEvent,
    ThiefEvent,
    LabyrinthEvent,
    RuneStoneEvent,
)