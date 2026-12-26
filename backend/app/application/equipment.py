from app.infrastructure.models import Item


HAND_SLOTS = ('main_hand', 'off_hand')


def weapon_grip(item: Item) -> str:
    return (item.effects or {}).get('grip', 'one_hand')


def can_dual_wield(item: Item) -> bool:
    effects = item.effects or {}
    return bool(effects.get('dual_wield', effects.get('weapon_type') in ('sword', 'dagger')))


def can_equip_in_slot(item: Item, slot: str) -> bool:
    '''Может ли предмет данного типа лежать в основном/втором слоте руки.'''
    if slot == 'main_hand':
        return item.type == 'weapon'
    if slot == 'off_hand':
        return item.type == 'seal' or (
            item.type == 'weapon' and weapon_grip(item) == 'one_hand' and can_dual_wield(item)
        )
    return False


def validate_hand_layout(main_item: Item | None, off_item: Item | None) -> str | None:
    '''Проверить итоговую раскладку рук. Возвращает текст ошибки или None.'''
    if main_item is not None and main_item.type != 'weapon':
        return 'В основной руке может быть только оружие.'
    if off_item is not None and off_item.type not in ('weapon', 'seal'):
        return 'Во второй руке может быть только одноручное оружие или Печать.'

    if main_item is not None and weapon_grip(main_item) == 'two_hand' and off_item is not None:
        return 'Двуручное оружие занимает обе руки — освободи вторую руку.'

    if off_item is None:
        return None

    if main_item is None:
        if off_item.type == 'seal':
            return 'Печать требует одноручное оружие в основной руке.'
        return 'Второе оружие можно взять только вместе с оружием в основной руке.'

    if off_item.type == 'seal':
        if weapon_grip(main_item) != 'one_hand':
            return 'Печать требует одноручное оружие в основной руке.'
        return None

    # Во второй руке — второе оружие: это парный хват.
    if weapon_grip(main_item) != 'one_hand' or weapon_grip(off_item) != 'one_hand':
        return 'В пару можно взять только два одноручных оружия.'
    if not can_dual_wield(main_item) or not can_dual_wield(off_item):
        return 'Это оружие нельзя использовать парой.'
    return None
