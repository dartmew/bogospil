from pydantic import BaseModel, ConfigDict


class PlayerOut(BaseModel):
    vk_id: int
    max_floor: int
    current_floor: int
    strength: int
    agility: int
    endurance: int
    luck: int
    accuracy: int
    concentration: int
    hp: int
    max_hp: int
    satiety: int
    gold: int
    reputation: int
    trophies: int
    trauma_count: int
    attack: int
    armor: int
    penetration: int


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    name: str
    type: str
    rarity: str
    tier: int
    effects: dict
    description: str


class InventoryItemOut(BaseModel):
    id: int
    quantity: int
    item: ItemOut


class EquipmentOut(BaseModel):
    slot: str
    item: ItemOut | None


class SkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    name: str
    slot_type: str
    effects: dict
    description: str


class SkillSlotOut(BaseModel):
    slot_type: str
    slot_index: int
    skill: SkillOut | None


class SkillSetIn(BaseModel):
    skill_id: int | None


class EquipmentSetIn(BaseModel):
    item_id: int | None