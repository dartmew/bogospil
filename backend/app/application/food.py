'''Трактир: меню блюд и временные пищевые бонусы.'''

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


FOOD_BUFF_BONUS = 3
FOOD_BUFF_MINUTES = 90
FOOD_BUFF_DURATION = timedelta(minutes=FOOD_BUFF_MINUTES)
FOOD_COOLDOWN_DURATION = FOOD_BUFF_DURATION

STAT_LABELS = {
    'strength': 'Сила',
    'agility': 'Ловкость',
    'endurance': 'Выносливость',
    'concentration': 'Концентрация',
}


@dataclass(frozen=True)
class FoodOffer:
    key: str
    name: str
    price: int
    description: str
    stat: str | None = None
    bonus: int = 0

    @property
    def special(self) -> bool:
        return self.stat is not None


FOOD_OFFERS = (
    FoodOffer(
        key='simple_meal',
        name='Простое блюдо',
        price=15,
        description='Сытное трактирное блюдо. Восстанавливает сытость и здоровье до полного.',
    ),
    FoodOffer(
        key='bull_heart',
        name='Бычье сердце с гарниром',
        price=150,
        stat='strength',
        bonus=FOOD_BUFF_BONUS,
        description='Насыщает, лечит раны и на 90 минут даёт +3 к Силе.',
    ),
    FoodOffer(
        key='quail_pot',
        name='Перепелка в горшочке',
        price=150,
        stat='agility',
        bonus=FOOD_BUFF_BONUS,
        description='Насыщает, лечит раны и на 90 минут даёт +3 к Ловкости.',
    ),
    FoodOffer(
        key='bear_liver',
        name='Медвежья печень жареная',
        price=150,
        stat='endurance',
        bonus=FOOD_BUFF_BONUS,
        description='Насыщает, лечит раны и на 90 минут даёт +3 к Выносливости.',
    ),
    FoodOffer(
        key='fried_tofu',
        name='Жареный тофу',
        price=150,
        stat='concentration',
        bonus=FOOD_BUFF_BONUS,
        description='Насыщает, лечит раны и на 90 минут даёт +3 к Концентрации.',
    ),
)
FOOD_BY_KEY = {offer.key: offer for offer in FOOD_OFFERS}
FOOD_BY_NAME = {offer.name: offer for offer in FOOD_OFFERS}
FOOD_BY_STAT = {offer.stat: offer for offer in FOOD_OFFERS if offer.stat}
SPECIAL_FOODS = tuple(offer for offer in FOOD_OFFERS if offer.special)


@dataclass(frozen=True)
class ActiveFoodBuff:
    stat: str
    stat_label: str
    name: str
    bonus: int
    expires_at: datetime
    remaining_seconds: int


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def active_food_buff(player, now: datetime | None = None) -> ActiveFoodBuff | None:
    now = _as_utc(now or utc_now())
    stat = getattr(player, 'food_buff_stat', None)
    until = getattr(player, 'food_buff_until', None)
    if not stat or until is None:
        return None
    until = _as_utc(until)
    if until <= now:
        return None
    offer = FOOD_BY_STAT.get(stat)
    if offer is None:
        return None
    return ActiveFoodBuff(
        stat=stat,
        stat_label=STAT_LABELS[stat],
        name=offer.name,
        bonus=offer.bonus,
        expires_at=until,
        remaining_seconds=max(0, math.ceil((until - now).total_seconds())),
    )


def food_bonus_for(player, stat: str, now: datetime | None = None) -> int:
    buff = active_food_buff(player, now)
    return buff.bonus if buff is not None and buff.stat == stat else 0


def food_cooldown_remaining(player, now: datetime | None = None) -> int:
    now = _as_utc(now or utc_now())
    until = getattr(player, 'food_cooldown_until', None)
    if until is None:
        return 0
    return max(0, math.ceil((_as_utc(until) - now).total_seconds()))


def format_duration(seconds: int) -> str:
    '''Компактная длительность для сообщений бота.'''
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f'{hours} ч {minutes} мин'
    if minutes:
        return f'{minutes} мин {secs} сек'
    return f'{secs} сек'
