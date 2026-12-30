from app.application.skills import (
    ACTIVE_SKILL_SLOT_PRICE, DEFAULT_PASSIVE_SKILL_SLOTS, MAX_ACTIVE_SKILL_SLOTS,
    PURCHASABLE_ACTIVE_SKILL_SLOTS, next_passive_slot_price,
)


def test_active_slots_cap_is_three_and_only_second_is_purchasable():
    assert MAX_ACTIVE_SKILL_SLOTS == 3
    assert PURCHASABLE_ACTIVE_SKILL_SLOTS == 2
    assert ACTIVE_SKILL_SLOT_PRICE == 25_000


def test_passive_slots_price_starts_at_25k_and_doubles_without_limit():
    assert DEFAULT_PASSIVE_SKILL_SLOTS == 2
    assert [next_passive_slot_price(count) for count in range(2, 10)] == [
        25_000, 50_000, 100_000, 200_000, 400_000, 800_000, 1_600_000, 3_200_000,
    ]
