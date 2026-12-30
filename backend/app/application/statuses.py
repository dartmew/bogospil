from enum import StrEnum


class ActionStatus(StrEnum):
    EVENT = 'event'
    ACTION = 'action'


class RestStatus(StrEnum):
    DEAD = 'dead'
    FULL = 'full'
    RESTING = 'resting'
    AMBUSH = 'ambush'


class EatStatus(StrEnum):
    FULL = 'full'
    NO_GOLD = 'no_gold'
    COOLDOWN = 'cooldown'
    NOT_FOUND = 'not_found'
    OK = 'ok'


class BuyStatus(StrEnum):
    OK = 'ok'
    NO_REPUTATION = 'no_reputation'
    NO_GOLD = 'no_gold'


class RingUpgradeStatus(StrEnum):
    OK = 'ok'
    NO_GOLD = 'no_gold'


class SkillSlotStatus(StrEnum):
    OK = 'ok'
    NOT_ENOUGH_GOLD = 'not_enough_gold'
    ACTIVE_SLOT_ALREADY_OPEN = 'active_slot_already_open'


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
    NEED_STAT_CHOICE = 'need_stat_choice'
    INVALID_STAT = 'invalid_stat'


class SmeltStatus(StrEnum):
    OK = 'ok'
    NOT_ENOUGH_CORES = 'not_enough_cores'
    INVENTORY_FULL = 'inventory_full'
    NO_RECIPE = 'no_recipe'


class ShopStatus(StrEnum):
    OK = 'ok'
    NOT_ENOUGH_GOLD = 'not_enough_gold'
    INVENTORY_FULL = 'inventory_full'
    NOT_FOUND = 'not_found'
    NOT_IN_INVENTORY = 'not_in_inventory'


class PavilionStatus(StrEnum):
    OK = 'ok'
    NOT_ENOUGH_GOLD = 'not_enough_gold'
    NOT_ENOUGH_REPUTATION = 'not_enough_reputation'
    NOT_ENOUGH_CORES = 'not_enough_cores'
    INVENTORY_FULL = 'inventory_full'
    NOT_FOUND = 'not_found'
    LEVEL_TOO_LOW = 'level_too_low'


class StanceStatus(StrEnum):
    OK = 'ok'
    UNCHANGED = 'unchanged'
    UNAVAILABLE = 'unavailable'
    UNKNOWN = 'unknown'
