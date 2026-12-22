import bridge from '@vkontakte/vk-bridge';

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
  effects: Record<string, number>;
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

export async function fetchInventory(): Promise<{ inventory: InventoryItemOut[]; equipment: EquipmentOut[] }> {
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
  await fetch(withLaunch(`/players/equipment/${slot}`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_id: itemId }),
  });
}

export async function unequipItem(slot: string): Promise<void> {
  await fetch(withLaunch(`/players/equipment/${slot}`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_id: null }),
  });
}

export async function sellItem(itemId: number): Promise<void> {
  await fetch(withLaunch(`/players/inventory/${itemId}/sell`), { method: 'POST' });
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
  const query = stat ? `?stat=${encodeURIComponent(stat)}` : '';
  const res = await fetch(withLaunch(`/players/inventory/${itemId}/use${query}`), { method: 'POST' });
  if (!res.ok) throw new Error('Use failed');
}

export interface SmeltResult {
  status: string;
  success: boolean;
  consumed: number;
  returned: number;
  gained: number;
  remaining_cores: number;
}

export async function smeltBeastCores(): Promise<SmeltResult> {
  const res = await fetch(withLaunch('/players/alchemy/smelt-core'), { method: 'POST' });
  if (!res.ok) throw new Error('Smelt failed');
  return res.json();
}

export interface ShopItemOut {
  item: ItemOut;
  price: number;
}

export async function fetchShopCatalog(): Promise<{ items: ShopItemOut[] }> {
  const res = await fetch('/players/shop/catalog');
  if (!res.ok) throw new Error('Shop not found');
  return res.json();
}

export async function buyShopItem(itemId: number): Promise<void> {
  const res = await fetch(withLaunch(`/players/shop/buy/${itemId}`), { method: 'POST' });
  if (!res.ok) throw new Error('Buy failed');
}
