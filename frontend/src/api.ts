import bridge from '@vkontakte/vk-bridge';

export interface FoodBuff {
  stat: 'strength' | 'agility' | 'endurance' | 'concentration';
  stat_label: string;
  name: string;
  bonus: number;
  expires_at: string;
  remaining_seconds: number;
}

export interface Player {
  vk_id: number;
  max_floor: number;
  current_floor: number;
  strength: number;
  agility: number;
  endurance: number;
  luck: number;
  accuracy: number;
  concentration: number;
  hp: number;
  max_hp: number;
  satiety: number;
  gold: number;
  reputation: number;
  trophies: number;
  trauma_count: number;
  attack: number;
  armor: number;
  penetration: number;
  food_buff: FoodBuff | null;
  food_cooldown_remaining_seconds: number;
}

export interface VkUser {
  first_name: string;
  last_name: string;
  photo_100: string;
  photo_200?: string;
}

export interface ItemOut {
  id: number;
  key: string;
  name: string;
  type: string;
  rarity: string;
  tier: number;
  effects: Record<string, unknown>;
  description: string;
}

export interface InventoryItemOut {
  id: number;
  quantity: number;
  item: ItemOut;
}

export interface EquipmentOut {
  slot: string;
  item: ItemOut | null;
}

export interface SkillOut {
  id: number;
  key: string;
  name: string;
  slot_type: string;
  effects: Record<string, number>;
  description: string;
}

export interface SkillSlotOut {
  slot_type: string;
  slot_index: number;
  skill: SkillOut | null;
}

const DEV_VK_ID = 858864694;

let bridgeInitPromise: Promise<void> | null = null;

// VK требует сообщить о готовности Mini App. Вне VK вызов тихо игнорируется.
export function initVkBridge(): Promise<void> {
  if (bridgeInitPromise === null) {
    bridgeInitPromise = Promise.resolve(bridge.send('VKWebAppInit'))
      .then(() => undefined)
      .catch(() => undefined);
  }
  return bridgeInitPromise;
}

// Сырые launch-параметры VK (включая sign). В веб-демо вне VK — фоллбэк на DEV_VK_ID.
function withLaunch(path: string): string {
  const q = window.location.search.replace(/^\?/, '');
  const query = q || `vk_user_id=${DEV_VK_ID}`;
  return `${path}${path.includes('?') ? '&' : '?'}${query}`;
}

export async function fetchPlayer(): Promise<Player> {
  const res = await fetch(withLaunch('/players'));
  if (!res.ok) throw new Error('Player not found');
  return res.json();
}

export async function getVkUser(): Promise<VkUser | null> {
  await initVkBridge();
  try {
    const data = await Promise.race([
      bridge.send('VKWebAppGetUserInfo'),
      new Promise((_, reject) => setTimeout(() => reject(new Error('not in VK')), 1000)),
    ]);
    return data as VkUser;
  } catch {
    return null;
  }
}

export async function fetchInventory(): Promise<{ inventory: InventoryItemOut[]; equipment: EquipmentOut[]; capacity: number }> {
  const res = await fetch(withLaunch('/players/inventory'));
  if (!res.ok) throw new Error('Inventory not found');
  return res.json();
}

export async function fetchSkills(): Promise<{ slots: SkillSlotOut[] }> {
  const res = await fetch(withLaunch('/players/skills'));
  if (!res.ok) throw new Error('Skills not found');
  return res.json();
}

export async function equipItem(slot: string, itemId: number): Promise<void> {
  const res = await fetch(withLaunch(`/players/equipment/${slot}`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_id: itemId }),
  });
  if (!res.ok) throw new Error(await apiErrorText(res, 'Не удалось надеть предмет.'));
}

export async function unequipItem(slot: string): Promise<void> {
  const res = await fetch(withLaunch(`/players/equipment/${slot}`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_id: null }),
  });
  if (!res.ok) throw new Error(await apiErrorText(res, 'Не удалось снять предмет.'));
}

async function apiErrorText(res: Response, fallback: string): Promise<string> {
  try {
    const body = await res.json() as { detail?: unknown };
    if (typeof body.detail === 'string' && body.detail.trim()) {
      if (body.detail === 'Inventory full') return 'В Пространственном кольце нет свободной ячейки.';
      return body.detail;
    }
  } catch {
    // Сервер мог вернуть не JSON — покажем понятный запасной текст.
  }
  return fallback;
}

export async function dropItem(itemId: number): Promise<void> {
  await fetch(withLaunch(`/players/inventory/${itemId}/drop`), { method: 'POST' });
}

export async function fetchSkillCatalog(): Promise<{ skills: SkillOut[] }> {
  const res = await fetch('/players/skills/catalog');
  if (!res.ok) throw new Error('Catalog not found');
  return res.json();
}

export async function insertBook(slotType: string, slotIndex: number, itemId: number): Promise<void> {
  await fetch(withLaunch(`/players/skills/${slotType}/${slotIndex}/insert/${itemId}`), { method: 'POST' });
}

export async function removeBook(slotType: string, slotIndex: number): Promise<void> {
  await fetch(withLaunch(`/players/skills/${slotType}/${slotIndex}/remove`), { method: 'POST' });
}

export async function useItem(itemId: number, stat?: string): Promise<void> {
  // Выбор характеристики идёт в теле запроса: query-string содержит подписанные VK launch-параметры,
  // и добавление к нему stat= ломает проверку sign на backend.
  const res = await fetch(withLaunch(`/players/inventory/${itemId}/use`), {
    method: 'POST',
    headers: stat ? { 'Content-Type': 'application/json' } : undefined,
    body: stat ? JSON.stringify({ stat }) : undefined,
  });
  if (!res.ok) throw new Error(await apiErrorText(res, 'Не удалось использовать предмет.'));
}
