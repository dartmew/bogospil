import random
import re

from app.adapters.vkbot import art
from app.domain.events import ALL_EVENTS


def test_every_manifest_entry_has_vk_attachment():
    manifest = art.load_art_manifest()
    assert set(manifest) == {'locations', 'monsters', 'events', 'tower'}
    assert [len(manifest[k]) for k in ('locations', 'monsters', 'events', 'tower')] == [17, 9, 13, 12]
    attachments = []
    for category in manifest.values():
        for entry in category.values():
            assert entry['file'].endswith('_final.png')
            assert re.fullmatch(r'photo-\d+_\d+', entry['attachment'])
            attachments.append(entry['attachment'])
    assert len(attachments) == len(set(attachments))


def test_all_events_have_art_for_both_variants():
    assert set(art.EVENT_ART) == {event.key for event in ALL_EVENTS}
    for event in ALL_EVENTS:
        for floor in (1, 2):
            assert art.event_attachment(event.key, floor)
    assert art.event_attachment('attack', 1) == art.event_attachment('attack', 2)
    assert art.event_attachment('unknown') is None


def test_every_monster_archetype_and_guardian_have_art():
    assert set(art.MONSTER_ART) == {'brute', 'runner', 'shooter', 'mimic', 'guardian'}
    for key in ('brute', 'runner', 'shooter'):
        assert art.monster_attachment(False, key, 1)
    assert art.monster_attachment(False, 'mimic', 1) == art.art_attachment('mimic_chest')
    assert art.monster_attachment(False, 'runner', 1) != art.monster_attachment(False, 'runner', 2)
    assert art.monster_attachment(True, 'brute', 1)
    assert art.monster_attachment(False, 'unknown', 1) is None


def test_locations_have_art():
    for location in (
        'city', 'trade_row', 'sect_quarter', 'tavern', 'guild', 'chapel',
        'alchemy_furnace', 'forge', 'merchant_shop', 'technique_pavilion', 'rest_campfire',
        'tower_entrance', 'tower_portal', 'tower_up', 'tower_down', 'arena',
    ):
        assert art.location_attachment(location, 1)
    assert art.location_attachment('tower') is None
    assert art.location_attachment('unknown') is None

    referenced = [key for keys in art.EVENT_ART.values() for key in keys]
    referenced += [key for keys in art.MONSTER_ART.values() for key in keys]
    referenced += [key for keys in art.LOCATION_ART.values() for key in keys]
    for key in referenced:
        assert art.art_attachment(key), f'Нет attachment для {key}'


def test_tower_backgrounds_are_random_and_all_available():
    assert len(art.TOWER_ART) == 12
    assert len(set(art.TOWER_ART)) == 12
    available = {art.art_attachment(key) for key in art.TOWER_ART}
    assert None not in available
    assert len(available) == 12
    picks = {art.random_tower_attachment(random.Random(seed)) for seed in range(30)}
    assert picks <= available
    assert len(picks) > 1


def test_empty_room_gets_random_tower_background():
    available = {art.art_attachment(key) for key in art.TOWER_ART}
    picks = {art.event_attachment('empty', rng=random.Random(seed)) for seed in range(30)}
    assert picks <= available
    assert len(picks) > 1
    assert art.event_attachment('empty', rng=random.Random(7)) == art.event_attachment('empty', rng=random.Random(7))


def test_death_and_resurrection_art_are_available():
    assert art.art_attachment('death')
    assert art.art_attachment('resurrection')
