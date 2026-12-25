from __future__ import annotations

import json
import random
from pathlib import Path


ART_MANIFEST_PATH = Path(__file__).with_name('art_manifest.json')


def load_art_manifest() -> dict:
    return json.loads(ART_MANIFEST_PATH.read_text(encoding='utf-8'))


_MANIFEST = load_art_manifest()
_ATTACHMENTS: dict[str, str] = {}
for _category in ('locations', 'monsters', 'events', 'tower'):
    for _key, _entry in _MANIFEST.get(_category, {}).items():
        if _entry.get('attachment'):
            _ATTACHMENTS[_key] = _entry['attachment']


TOWER_ART = (
    'tower_ancient_grove_20101',
    'tower_flower_field_20447',
    'tower_crystal_cavern_20663',
    'tower_mist_lake_20883',
    'tower_ice_cavern_30101',
    'tower_ice_cavern_30223',
    'tower_lava_cavern_30331',
    'tower_lava_cavern_30443',
    'tower_root_cavern_30557',
    'tower_root_cavern_30667',
    'tower_waterfall_cavern_30773',
    'tower_waterfall_cavern_30889',
)

EVENT_ART = {
    'empty': TOWER_ART,
    'attack': ('ambush',),
    'chest': ('jade_chest',),
    'thief': ('thief_critter',),
    'labyrinth': ('mist_labyrinth',),
    'runes': ('dao_stone',),
}

LOCATION_ART = {
    'city': ('city_square_no_people',),
    'trade_row': ('trade_row',),
    'sect_quarter': ('sect_quarter',),
    'tavern': ('drunken_phoenix_tavern',),
    'guild': ('guild_hall',),
    'chapel': ('ancestors_altar',),
    # Локации ниже пока не имеют собственных экранов в боте,
    # но их attachment уже готовы для будущих обработчиков.
    'alchemy_furnace': ('alchemy_furnace',),
    'forge': ('forge',),
    'merchant_shop': ('merchant_shop',),
    'technique_pavilion': ('technique_pavilion',),
    'rest_campfire': ('rest_campfire',),
    'tower_entrance': ('tower_entrance',),
    'tower_portal': ('tower_portal',),
    'tower_up': ('tower_up',),
    'tower_down': ('tower_down',),
    'arena': ('arena',),
}

MONSTER_ART = {
    'brute': ('stone_guardian',),
    'runner': ('wolf_yao', 'wolf_yao_alt'),
    'shooter': ('shadow_fox',),
    'mimic': ('mimic_chest',),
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


def event_attachment(event_key: str, floor: int = 1, rng: random.Random | None = None) -> str | None:
    if event_key == 'empty':
        # «Пустой зал» получает случайный из 12 фонов Башни при каждом показе.
        return random_tower_attachment(rng)
    return _pick_variant(EVENT_ART.get(event_key, ()), floor)


def location_attachment(location: str, floor: int = 1) -> str | None:
    return _pick_variant(LOCATION_ART.get(location, ()), floor)


def random_tower_attachment(rng: random.Random | None = None) -> str | None:
    '''Случайный фон Башни из выбранного набора (каждый показ — новый выбор).'''
    rng = rng or random.Random()
    return art_attachment(rng.choice(TOWER_ART))


def monster_attachment(is_guardian: bool, archetype_key: str, floor: int = 1) -> str | None:
    key = 'guardian' if is_guardian else archetype_key
    return _pick_variant(MONSTER_ART.get(key, ()), floor)
