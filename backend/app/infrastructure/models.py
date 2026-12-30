from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, String, Text, func, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db import Base


class Player(Base):
    __tablename__ = 'players'

    id: Mapped[int] = mapped_column(primary_key=True)
    vk_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)

    max_floor: Mapped[int] = mapped_column(Integer, default=1)
    current_floor: Mapped[int] = mapped_column(Integer, default=1)

    strength: Mapped[int] = mapped_column(Integer, default=5)
    agility: Mapped[int] = mapped_column(Integer, default=5)
    endurance: Mapped[int] = mapped_column(Integer, default=5)
    strength_purchases: Mapped[int] = mapped_column(Integer, default=0)
    agility_purchases: Mapped[int] = mapped_column(Integer, default=0)
    endurance_purchases: Mapped[int] = mapped_column(Integer, default=0)
    concentration_purchases: Mapped[int] = mapped_column(Integer, default=0)
    luck: Mapped[int] = mapped_column(Integer, default=5)
    accuracy: Mapped[int] = mapped_column(Integer, default=5)
    concentration: Mapped[int] = mapped_column(Integer, default=5)
    strength_progress: Mapped[float] = mapped_column(Float, default=0.0)
    agility_progress: Mapped[float] = mapped_column(Float, default=0.0)
    endurance_progress: Mapped[float] = mapped_column(Float, default=0.0)
    concentration_progress: Mapped[float] = mapped_column(Float, default=0.0)
    stance: Mapped[str | None] = mapped_column(String(16), nullable=True, default=None)

    hp: Mapped[int] = mapped_column(Integer, default=45)
    satiety: Mapped[int] = mapped_column(Integer, default=100)
    ring_upgrades: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    food_buff_stat: Mapped[str | None] = mapped_column(String(16), nullable=True, default=None)
    food_buff_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    food_cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)

    gold: Mapped[int] = mapped_column(Integer, default=0)
    reputation: Mapped[int] = mapped_column(Integer, default=0)
    trophies: Mapped[int] = mapped_column(Integer, default=0)

    trauma_count: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Item(Base):
    __tablename__ = 'items'

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    type: Mapped[str] = mapped_column(String(32))       # weapon / armor_head / ... / consumable / artifact
    rarity: Mapped[str] = mapped_column(String(16), default='common')
    tier: Mapped[int] = mapped_column(Integer, default=1)
    effects: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"damage": 5, "armor": 3, "heal_percent": 100, ...}
    description: Mapped[str] = mapped_column(Text, default='')
    stackable: Mapped[bool] = mapped_column(Boolean, default=False)


class Skill(Base):
    __tablename__ = 'skills'

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    slot_type: Mapped[str] = mapped_column(String(16))  # active / passive
    effects: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"damage": 10, "cooldown": 2, "stat_bonus": {...}}
    description: Mapped[str] = mapped_column(Text, default='')


class InventoryItem(Base):
    __tablename__ = 'inventory_items'

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey('players.id', ondelete='CASCADE'), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey('items.id', ondelete='RESTRICT'))
    quantity: Mapped[int] = mapped_column(Integer, default=1)


class EquipmentSlot(Base):
    __tablename__ = 'equipment_slots'

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey('players.id', ondelete='CASCADE'), index=True)
    slot: Mapped[str] = mapped_column(String(32))  # weapon/head/body/legs/feet/hands/necklace/ring1/ring2
    item_id: Mapped[int | None] = mapped_column(ForeignKey('items.id', ondelete='SET NULL'), nullable=True)


class SkillSlot(Base):
    __tablename__ = 'skill_slots'

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey('players.id', ondelete='CASCADE'), index=True)
    slot_type: Mapped[str] = mapped_column(String(16))   # active / passive
    slot_index: Mapped[int] = mapped_column(Integer)     # номер слота (0, 1, ...)
    skill_id: Mapped[int | None] = mapped_column(ForeignKey('skills.id', ondelete='SET NULL'), nullable=True)


class Archetype(Base):
    __tablename__ = 'archetypes'

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    hp_mod: Mapped[float] = mapped_column(Float, default=1.0)
    damage_mod: Mapped[float] = mapped_column(Float, default=1.0)
    armor_mod: Mapped[float] = mapped_column(Float, default=1.0)
    agility_mod: Mapped[float] = mapped_column(Float, default=1.0)
    accuracy_mod: Mapped[float] = mapped_column(Float, default=1.0)
