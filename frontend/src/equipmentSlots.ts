import type { EquipmentOut, ItemOut } from './api';

export interface EquipmentSlotDef {
  key: string;
  label: string;
  shortLabel: string;
  glyph: string;
  /** Позиция центра ячейки в процентах от сцены с силуэтом. */
  x: number;
  y: number;
  cultivation?: boolean;
}

export const CULTIVATION_LEVEL_REQUIRED = 10;

/**
 * Десять реальных слотов экипировки. Координаты подобраны по SVG-силуэту:
 * голова, шея, грудь, руки, два кольца, ноги и обувь.
 */
export const EQUIPMENT_SLOTS: EquipmentSlotDef[] = [
  { key: 'head', label: 'Голова', shortLabel: 'Голова', glyph: '冠', x: 50, y: 10 },
  { key: 'necklace', label: 'Ожерелье', shortLabel: 'Ожерелье', glyph: '佩', x: 50, y: 22 },
  { key: 'body', label: 'Одеяние', shortLabel: 'Одеяние', glyph: '衣', x: 50, y: 34.5 },
  { key: 'main_hand', label: 'Основная рука', shortLabel: 'Осн. рука', glyph: '兵', x: 13.5, y: 47.5 },
  { key: 'off_hand', label: 'Вторая рука', shortLabel: 'Втор. рука', glyph: '印', x: 86.5, y: 47.5 },
  { key: 'hands', label: 'Перчатки', shortLabel: 'Перчатки', glyph: '护', x: 50, y: 47.5 },
  { key: 'ring1', label: 'Кольцо I', shortLabel: 'Кольцо I', glyph: '戒', x: 16.5, y: 70 },
  { key: 'ring2', label: 'Кольцо II', shortLabel: 'Кольцо II', glyph: '戒', x: 83.5, y: 70 },
  { key: 'legs', label: 'Ноги', shortLabel: 'Ноги', glyph: '裳', x: 50, y: 79 },
  { key: 'feet', label: 'Обувь', shortLabel: 'Обувь', glyph: '履', x: 50, y: 92 },
];

/** Отдельный слот техники культивации. */
export const CULTIVATION_SLOT: EquipmentSlotDef = {
  key: 'cultivation_technique',
  label: 'Техника культивации',
  shortLabel: 'Культивация',
  glyph: '功',
  x: 50,
  y: 60.5,
  cultivation: true,
};

export const DOLL_SLOTS: EquipmentSlotDef[] = [
  ...EQUIPMENT_SLOTS,
  CULTIVATION_SLOT,
];

const SLOT_BY_KEY = new Map(DOLL_SLOTS.map((slot) => [slot.key, slot]));

export const SLOT_NAMES: Record<string, string> = Object.fromEntries(
  DOLL_SLOTS.map((slot) => [slot.key, slot.label]),
);

const SLOT_TO_TYPE: Record<string, string> = {
  head: 'armor_head',
  body: 'armor_body',
  legs: 'armor_legs',
  feet: 'armor_feet',
  hands: 'armor_hands',
  necklace: 'necklace',
  ring1: 'ring',
  ring2: 'ring',
  cultivation_technique: 'cultivation_technique',
};

const HAND_SLOTS = ['main_hand', 'off_hand'];

export function slotDef(key: string): EquipmentSlotDef | undefined {
  return SLOT_BY_KEY.get(key);
}

export function equippedMap(equipment: EquipmentOut[]): Record<string, ItemOut | null> {
  const result: Record<string, ItemOut | null> = {};
  for (const entry of equipment) result[entry.slot] = entry.item;
  return result;
}

export function weaponGrip(item: ItemOut): string {
  return String(item.effects?.grip ?? 'one_hand');
}

export function canDualWield(item: ItemOut): boolean {
  if (typeof item.effects?.dual_wield === 'boolean') return item.effects.dual_wield;
  return item.effects?.weapon_type === 'sword' || item.effects?.weapon_type === 'dagger';
}

export function canEquipInSlot(item: ItemOut, slot: string): boolean {
  if (slot === 'main_hand') return item.type === 'weapon';
  if (slot === 'off_hand') {
    return item.type === 'seal'
      || (item.type === 'weapon' && weaponGrip(item) === 'one_hand' && canDualWield(item));
  }
  return item.type === SLOT_TO_TYPE[slot];
}

/** Те же правила рук, что и в backend/app/application/equipment.py. */
export function validateHands(main: ItemOut | null | undefined, off: ItemOut | null | undefined): string | null {
  if (main && main.type !== 'weapon') return 'В основной руке может быть только оружие.';
  if (off && off.type !== 'weapon' && off.type !== 'seal') return 'Во второй руке может быть только одноручное оружие или печать.';
  if (main && weaponGrip(main) === 'two_hand' && off) return 'Двуручное оружие занимает обе руки — освободи вторую руку.';
  if (!off) return null;
  if (!main) {
    if (off.type === 'seal') return 'Печати нужно одноручное оружие в основной руке.';
    return 'Второе оружие можно взять только вместе с оружием в основной руке.';
  }
  if (off.type === 'seal') {
    if (weaponGrip(main) !== 'one_hand') return 'Печати нужно одноручное оружие в основной руке.';
    return null;
  }
  if (weaponGrip(main) !== 'one_hand' || weaponGrip(off) !== 'one_hand') return 'В пару можно взять только два одноручных оружия.';
  if (!canDualWield(main) || !canDualWield(off)) return 'Это оружие нельзя использовать парой.';
  return null;
}

/** Причина, по которой предмет нельзя положить в слот, или null, если можно. */
export function equipError(item: ItemOut, slot: string, items: Record<string, ItemOut | null>, playerLevel = Number.POSITIVE_INFINITY): string | null {
  const def = slotDef(slot);
  if (!def) return 'Такого слота экипировки нет.';
  if (!canEquipInSlot(item, slot)) {
    if (item.type === 'book') return 'Книги надеваются в слоты техник, а не на силуэт.';
    if (item.type === 'consumable' || item.type === 'material' || item.type === 'artifact') return 'Этот предмет нельзя экипировать.';
    return `«${item.name}» не подходит для слота «${def.label}».`;
  }
  if (slot === 'cultivation_technique' && playerLevel < CULTIVATION_LEVEL_REQUIRED) {
    return 'Техника культивации доступна с 10-й ступени.';
  }
  if (!HAND_SLOTS.includes(slot)) return null;
  const main = slot === 'main_hand' ? item : items.main_hand;
  const off = slot === 'off_hand' ? item : items.off_hand;
  return validateHands(main, off);
}

/** Причина, по которой предмет нельзя снять, или null, если можно. */
export function unequipError(slot: string, items: Record<string, ItemOut | null>): string | null {
  if (slot !== 'main_hand' || !items.off_hand) return null;
  return items.off_hand.type === 'seal'
    ? 'Сначала сними печать из второй руки — без основной руки она не работает.'
    : 'Сначала сними оружие из второй руки.';
}

/** Предпочтительный слот для действия «Надеть» по клику: сначала пустой подходящий. */
export function preferredEquipSlot(item: ItemOut, items: Record<string, ItemOut | null>, playerLevel = Number.POSITIVE_INFINITY): string | null {
  const possible = DOLL_SLOTS
    .filter((slot) => equipError(item, slot.key, items, playerLevel) === null)
    .map((slot) => slot.key);
  if (possible.length === 0) return null;
  return possible.find((slot) => !items[slot]) ?? possible[0];
}

export function autoEquipError(item: ItemOut, items: Record<string, ItemOut | null>, playerLevel = Number.POSITIVE_INFINITY): string {
  if (item.type === 'cultivation_technique') {
    if (playerLevel < CULTIVATION_LEVEL_REQUIRED) return 'Техника культивации доступна с 10-й ступени.';
    return 'Не удалось надеть технику культивации.';
  }
  if (item.type === 'book') return 'Книги надеваются в слоты техник, а не на силуэт.';
  if (item.type === 'weapon') {
    if (weaponGrip(item) === 'two_hand' && items.off_hand) return 'Двуручное оружие занимает обе руки — сначала освободи вторую руку.';
    if (weaponGrip(item) !== 'one_hand') return 'Для двуручного оружия нужна свободная вторая рука.';
    if (!canDualWield(item) && items.main_hand) return 'Это оружие нельзя взять во вторую руку.';
    if (!items.main_hand) return 'Не удалось подобрать слот для оружия.';
    return 'Сейчас оружие нельзя надеть: проверь занятые руки.';
  }
  if (item.type === 'seal') return 'Печати нужно одноручное оружие в основной руке.';
  if (item.type === 'ring') return 'Оба кольцевых слота заняты.';
  if (item.type === 'necklace') return 'Слот ожерелья недоступен.';
  if (item.type.startsWith('armor_')) return 'Подходящий слот одежды сейчас недоступен.';
  return 'Этот предмет нельзя экипировать.';
}

export { HAND_SLOTS };
