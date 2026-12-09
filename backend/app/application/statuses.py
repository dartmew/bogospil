from enum import StrEnum


class ActionStatus(StrEnum):
    EVENT = 'event'
    ACTION = 'action'


class RestStatus(StrEnum):
    DEAD = 'dead'
    FULL = 'full'
    RESTING = 'resting'


class EatStatus(StrEnum):
    FULL = 'full'
    NO_GOLD = 'no_gold'
    OK = 'ok'


class BuyStatus(StrEnum):
    OK = 'ok'
    NO_REPUTATION = 'no_reputation'


class TraumaStatus(StrEnum):
    FREE = 'free'
    PAID = 'paid'
    NO_TRAUMA = 'no_trauma'
    NO_REPUTATION = 'no_reputation'


class PotionStatus(StrEnum):
    OK = 'ok'
    ALREADY_USED = 'already_used'
    NO_ITEM = 'no_item'
    NO_PLAYER = 'no_player'