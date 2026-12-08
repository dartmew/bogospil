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

export async function getVkId(): Promise<number> {
  try {
    const data = await Promise.race([
      bridge.send('VKWebAppGetLaunchParams'),
      new Promise((_, reject) => setTimeout(() => reject(new Error('not in VK')), 1000)),
    ]);
    return (data as { vk_user_id: number }).vk_user_id;
  } catch {
    return DEV_VK_ID;
  }
}

export async function fetchPlayer(): Promise<Player> {
  const vkId = await getVkId();
  const res = await fetch(`/players/${vkId}`);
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
  const vkId = await getVkId();
  const res = await fetch(`/players/${vkId}/inventory`);
  if (!res.ok) throw new Error('Inventory not found');
  return res.json();
}

export async function fetchSkills(): Promise<{ slots: SkillSlotOut[] }> {
  const vkId = await getVkId();
  const res = await fetch(`/players/${vkId}/skills`);
  if (!res.ok) throw new Error('Skills not found');
  return res.json();
}

export async function equipItem(slot: string, itemId: number): Promise<void> {
  const vkId = await getVkId();
  await fetch(`/players/${vkId}/equipment/${slot}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_id: itemId }),
  });
}

export async function unequipItem(slot: string): Promise<void> {
  const vkId = await getVkId();
  await fetch(`/players/${vkId}/equipment/${slot}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ item_id: null }),
  });
}

export async function sellItem(itemId: number): Promise<void> {
  const vkId = await getVkId();
  await fetch(`/players/${vkId}/inventory/${itemId}/sell`, { method: 'POST' });
}

export async function dropItem(itemId: number): Promise<void> {
  const vkId = await getVkId();
  await fetch(`/players/${vkId}/inventory/${itemId}/drop`, { method: 'POST' });
}

export async function fetchSkillCatalog(): Promise<{ skills: SkillOut[] }> {
  const res = await fetch('/players/skills/catalog');
  if (!res.ok) throw new Error('Catalog not found');
  return res.json();
}

export async function insertBook(slotType: string, slotIndex: number, itemId: number): Promise<void> {
  const vkId = await getVkId();
  await fetch(`/players/${vkId}/skills/${slotType}/${slotIndex}/insert/${itemId}`, { method: 'POST' });
}

export async function removeBook(slotType: string, slotIndex: number): Promise<void> {
  const vkId = await getVkId();
  await fetch(`/players/${vkId}/skills/${slotType}/${slotIndex}/remove`, { method: 'POST' });
}

export async function useItem(itemId: number): Promise<void> {
  const vkId = await getVkId();
  await fetch(`/players/${vkId}/inventory/${itemId}/use`, { method: 'POST' });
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
  const vkId = await getVkId();
  const res = await fetch(`/players/${vkId}/shop/buy/${itemId}`, { method: 'POST' });
  if (!res.ok) throw new Error('Buy failed');
}