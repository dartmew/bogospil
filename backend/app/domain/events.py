import random
from dataclasses import dataclass


@dataclass
class EventOption:
    '''Вариант выбора в событии (в боте станет кнопкой клавиатуры).'''
    label: str
    result: str


@dataclass
class EventResult:
    '''Исход события: текст + изменения золота/HP.'''
    text: str
    gold_delta: int = 0
    hp_delta: int = 0        # отрицательное = урон
    start_battle: bool = False
    battle_monster: str | None = None   # ключ особого противника, если бой не из засады


class ResearchEvent:
    '''Базовый класс события «Исследовать».'''
    key: str = 'base'
    weight: int = 10
    description: str = ''
    options: tuple[EventOption, ...] = ()

    def resolve(self, rng: random.Random, gold: int = 0, option_index: int = 0) -> EventResult:
        raise NotImplementedError

    def __repr__(self) -> str:
        return f'{type(self).__name__}()'


class EmptyRoomEvent(ResearchEvent):
    '''Пустой зал — только описание, без действий.'''
    key = 'empty'
    weight = 50
    description = 'Ты входишь в пустой зал. Пыль, эхо шагов — и ничего больше.'
    options = ()


class AttackEvent(ResearchEvent):
    key = 'attack'
    weight = 25
    description = 'Из тумана выскакивают демонические звери!'
    options = (
        EventOption('Сражаться', 'battle'),
        EventOption('Прокрасться', 'sneak'),
    )

    def resolve(self, rng, gold=0, option_index=0):
        return EventResult(text=self.description, start_battle=True)


class ChestEvent(ResearchEvent):
    key = 'chest'
    weight = 20
    mimic_chance = 0.2
    description = 'Перед тобой — нефритовый сундук.'
    options = (EventOption('Открыть', 'reward'),)

    def resolve(self, rng, gold=0, option_index=0):
        if rng.random() < self.mimic_chance:
            return EventResult(
                text='Сундук щёлкает зубами — это мимик! Он бросается на тебя!',
                start_battle=True,
                battle_monster='mimic',
            )
        if rng.random() < 0.5:
            found = int(10 + rng.random() * 40)
            return EventResult(text=f'В нефритовом сундуке {found} золота!', gold_delta=found)
        return EventResult(text='Сундук пуст.')


class ThiefEvent(ResearchEvent):
    key = 'thief'
    weight = 15
    description = 'Зверёк-воришка срывает у тебя кошель!'
    options = (EventOption('Догнать', 'reward'), EventOption('Отпустить', 'nothing'))

    def resolve(self, rng, gold=0, option_index=0):
        if option_index == 0:  # догнать
            if rng.random() < 0.5:
                return EventResult(text='Ты догнал зверька и вернул кошель!')
            stolen = max(1, int(gold * 0.1))
            return EventResult(text=f'Не догнал! Зверёк украл {stolen} золота.', gold_delta=-stolen)
        return EventResult(text='Ты отпустил зверька.')  # отпустить


class LabyrinthEvent(ResearchEvent):
    key = 'labyrinth'
    weight = 10
    description = 'Лабиринт тумана. Три коридора, но верный один.'
    options = (EventOption('Левый', 'penalty'), EventOption('Средний', 'penalty'), EventOption('Правый', 'reward'))

    def resolve(self, rng, gold=0, option_index=0):
        correct = int(rng.random() * 3)
        if option_index == correct:
            return EventResult(text='Верный путь! Ты нашёл награду.', gold_delta=30)
        return EventResult(text='Тупик. Ты поранился о стены.', hp_delta=-10)


class RuneStoneEvent(ResearchEvent):
    key = 'runes'
    weight = 5
    description = 'Перед тобой — Камень Дао.'
    options = (EventOption('Выбрать руну', 'reward'),)

    def resolve(self, rng, gold=0, option_index=0):
        if rng.random() < 0.5:
            return EventResult(text='Руны совпали! Награда.', gold_delta=25)
        return EventResult(text='Руны не совпали.')


ALL_EVENTS: tuple[type[ResearchEvent], ...] = (
    AttackEvent, ChestEvent, ThiefEvent, LabyrinthEvent, RuneStoneEvent, EmptyRoomEvent
)
