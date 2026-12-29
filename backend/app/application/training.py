from app.infrastructure.models import Player
from app.infrastructure.training_repository import TrainingRepository
from app.application.cultivation import equipped_cultivation_effects, training_growth_multiplier


TRAINING_STATS = ('strength', 'agility', 'endurance', 'concentration')
TRAINING_GAIN_PER_ACTION = 1.0
TRAINING_BATTLE_CAP = 8.0
TRAINING_THRESHOLD_BASE = 60
TRAINING_THRESHOLD_STEP = 40


def floor_growth_multiplier(current_floor: int, level: int) -> float:
    '''Множитель тренировки: N — 1.0, N−1 — 0.5, N−2 — 0.25, ниже — 0.'''
    delta = level - current_floor
    if delta <= 0:
        return 1.0
    return {1: 0.5, 2: 0.25}.get(delta, 0.0)


def training_threshold(stat_value: int) -> int:
    '''Сколько очков прогресса нужно для +1 при текущем значении стата.'''
    return TRAINING_THRESHOLD_BASE + TRAINING_THRESHOLD_STEP * (stat_value - 5)


async def award_training(session, player: Player, vk_id: int, stat: str,
                         units: float = TRAINING_GAIN_PER_ACTION) -> bool:
    '''Начислить скрытый прогресс стата. True — стат вырос на 1.

    Вызывающий код отвечает за commit сессии. Прогресс сверх порога переносится
    на следующий уровень; общий лимит за бой хранится в Redis.
    '''
    if stat not in TRAINING_STATS:
        raise ValueError(f'Unknown training stat: {stat}')
    cultivation_effects = await equipped_cultivation_effects(session, player.id)
    growth = training_growth_multiplier(cultivation_effects, stat)
    gain = units * floor_growth_multiplier(player.current_floor, player.max_floor) * growth
    if gain <= 0:
        return False
    allowed = await TrainingRepository().add_capped(vk_id, gain, TRAINING_BATTLE_CAP)
    if allowed <= 0:
        return False

    progress_field = f'{stat}_progress'
    progress = float(getattr(player, progress_field) or 0.0) + allowed
    leveled = False
    while progress >= training_threshold(getattr(player, stat)):
        progress -= training_threshold(getattr(player, stat))
        setattr(player, stat, getattr(player, stat) + 1)
        leveled = True
    setattr(player, progress_field, progress)
    return leveled
