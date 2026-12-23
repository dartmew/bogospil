from __future__ import annotations

import json
from pathlib import Path


ART_MANIFEST_PATH = Path(__file__).with_name('art_manifest.json')


def load_art_manifest() -> dict:
    return json.loads(ART_MANIFEST_PATH.read_text(encoding='utf-8'))


_MANIFEST = load_art_manifest()
_ATTACHMENTS: dict[str, str] = {}
for _category in ('locations', 'monsters', 'events'):
    for _key, _entry in _MANIFEST.get(_category, {}).items():
        if _entry.get('attachment'):
            _ATTACHMENTS[_key] = _entry['attachment']


EVENT_ART = {
    'empty': ('empty_hall_1', 'empty_hall_2'),
    'attack': ('tower_forest_1', 'tower_forest_2'),
    'chest': ('jade_chest',),
    'thief': ('thief_critter',),
    'labyrinth': ('mist_labyrinth',),
    'runes': ('dao_stone',),
}

LOCATION_ART = {
    'city': ('city_square',),
    'tavern': ('drunken_phoenix_tavern',),
    'guild': ('guild_hall',),
    'chapel': ('ancestors_altar',),
    'tower': ('corridor_1', 'corridor_2'),
    # Локации ниже пока не имеют собственных экранов в боте,
    # но их attachment уже готовы для будущих обработчиков.
    'alchemy_furnace': ('alchemy_furnace',),
    'forge': ('forge',),
    'merchant_shop': ('merchant_shop',),
    'technique_pavilion': ('technique_pavilion',),
    'arena': ('arena',),
}

MONSTER_ART = {
    'brute': ('stone_guardian',),
    'runner': ('wolf_yao', 'wolf_yao_alt'),
    'shooter': ('shadow_fox',),
    'guardian': ('guardian_armored',),
}


def art_attachment(key: str) -> str | None:
    '''VK attachment для арт-ключа из манифеста (None, если ещё не загружен).'''
    return _ATTACHMENTS.get(key)


def _pick_variant(keys: tuple[str, ...], floor: int) -> str | None:
    if not keys:
        return None
    # Чередуем варианты по этажу: этаж 1 — первый, этаж 2 — второй и т.д.
    return art_attachment(keys[(max(1, floor) - 1) % len(keys)])


def event_attachment(event_key: str, floor: int = 1) -> str | None:
    return _pick_variant(EVENT_ART.get(event_key, ()), floor)


def location_attachment(location: str, floor: int = 1) -> str | None:
    return _pick_variant(LOCATION_ART.get(location, ()), floor)


def monster_attachment(is_guardian: bool, archetype_key: str, floor: int = 1) -> str | None:
    key = 'guardian' if is_guardian else archetype_key
    return _pick_variant(MONSTER_ART.get(key, ()), floor)
