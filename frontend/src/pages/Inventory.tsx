import { useEffect, useState } from 'react';
import { Alert, Spinner } from '@vkontakte/vkui';
import { dropItem, equipItem, fetchInventory, fetchSkillCatalog, fetchSkills, insertBook, removeBook, sellItem, smeltBeastCores as smeltBeastCoresRequest, unequipItem, useItem as consumeItemRequest } from '../api';
import type { EquipmentOut, InventoryItemOut, ItemOut, SkillOut, SkillSlotOut } from '../api';
import { ItemIcon } from '../components/ItemIcon';

const SLOT_NAMES: Record<string, string> = {
  weapon: 'Оружие', head: 'Голова', body: 'Тело', legs: 'Ноги',
  feet: 'Обувь', hands: 'Руки', necklace: 'Ожерелье', ring1: 'Кольцо', ring2: 'Кольцо',
};

const TYPE_TO_SLOT: Record<string, string> = {
  weapon: 'weapon', armor_head: 'head', armor_body: 'body', armor_legs: 'legs',
  armor_feet: 'feet', armor_hands: 'hands', necklace: 'necklace', ring: 'ring1',
};

const SLOT_TO_TYPE: Record<string, string> = {
  weapon: 'weapon', head: 'armor_head', body: 'armor_body', legs: 'armor_legs',
  feet: 'armor_feet', hands: 'armor_hands', necklace: 'necklace', ring1: 'ring', ring2: 'ring',
};

const SLOT_ORDER = ['head', 'necklace', 'body', 'hands', 'ring1', 'ring2', 'weapon', 'legs', 'feet'];

const PERMANENT_STAT_OPTIONS = [
  ['strength', 'Сила'],
  ['agility', 'Ловкость'],
  ['endurance', 'Выносливость'],
  ['luck', 'Удача'],
  ['accuracy', 'Точность'],
] as const;

const boxStyle = { background: 'var(--vkui--color_background_secondary)', borderRadius: 12, padding: 12 } as const;
const labelStyle = { color: 'var(--vkui--color_text_secondary)', fontSize: 13 } as const;

type SheetState = { item: ItemOut; source: 'inventory' | 'equipment'; slot?: string } | null;
type SkillSheetState = { slotType: string; slotIndex: number; skill: SkillOut | null } | null;
type EquipSheetState = { slot: string; item: ItemOut | null } | null;

export default function Inventory({ onChanged }: { onChanged: () => void }) {
  const [inventory, setInventory] = useState<InventoryItemOut[]>([]);
  const [equipment, setEquipment] = useState<EquipmentOut[]>([]);
  const [skills, setSkills] = useState<SkillSlotOut[]>([]);
  const [catalog, setCatalog] = useState<SkillOut[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [sheet, setSheet] = useState<SheetState>(null);
  const [skillSheet, setSkillSheet] = useState<SkillSheetState>(null);
  const [equipSheet, setEquipSheet] = useState<EquipSheetState>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = async () => {
    const [inv, sk, cat] = await Promise.all([fetchInventory(), fetchSkills(), fetchSkillCatalog()]);
    setInventory(inv.inventory);
    setEquipment(inv.equipment);
    setSkills(sk.slots);
    setCatalog(cat.skills);
  };

  useEffect(() => {
    load().finally(() => setLoaded(true));
  }, []);

  const bookSlotType = (item: ItemOut): string | null => {
    const skillId = item.effects?.skill_id as number | undefined;
    if (!skillId) return null;
    return catalog.find((c) => c.id === skillId)?.slot_type ?? null;
  };

  const equipBook = async (item: ItemOut) => {
    const slotType = bookSlotType(item);
    if (!slotType) return;
    const emptySlot = skills.find((s) => s.slot_type === slotType && !s.skill);
    if (!emptySlot) return;
    await insertBook(emptySlot.slot_type, emptySlot.slot_index, item.id);
    setSheet(null);
    await load();
  };

  const equip = async (s: SheetState) => {
    if (!s) return;
    if (s.item.type === 'book') {
      await equipBook(s.item);
      return;
    }
    const slot = TYPE_TO_SLOT[s.item.type];
    if (!slot) return;
    await equipItem(slot, s.item.id);
    setSheet(null);
    await load();
    onChanged();
  };

  const unequip = async (s: SheetState) => {
    if (!s?.slot) return;
    await unequipItem(s.slot);
    setSheet(null);
    await load();
    onChanged();
  };

  const consumeInventoryItem = async (s: SheetState, stat?: string) => {
    if (!s) return;
    await consumeItemRequest(s.item.id, stat);
    setSheet(null);
    await load();
    onChanged();
  };

  const sell = async (s: SheetState) => {
    if (!s) return;
    await sellItem(s.item.id);
    setSheet(null);
    await load();
    onChanged();
  };

  const drop = async (s: SheetState) => {
    if (!s) return;
    await dropItem(s.item.id);
    setSheet(null);
    await load();
    onChanged();
  };

  const beastCoresCount = inventory.find((inv) => inv.item.key === 'beast_core')?.quantity ?? 0;

  const smeltBeastCores = async () => {
    try {
      const r = await smeltBeastCoresRequest();
      setNotice(r.success
        ? '🔥 Алхимическая печь: успех! Получено Небесное ядро.'
        : `🔥 Алхимическая печь: неудача. Потеряно ${r.consumed - r.returned} Ядер зверя.`);
      setSheet(null);
      await load();
      onChanged();
    } catch {
      setNotice('Алхимическая печь: не хватает Ядер зверя или инвентарь полон.');
    }
  };

  const equipToSlot = async (slot: string, itemId: number) => {
    await equipItem(slot, itemId);
    setEquipSheet(null);
    await load();
    onChanged();
  };

  const insertSkillBook = async (slot: { slotType: string; slotIndex: number }, itemId: number) => {
    await insertBook(slot.slotType, slot.slotIndex, itemId);
    setSkillSheet(null);
    await load();
  };

  const removeSkillBook = async (slot: { slotType: string; slotIndex: number }) => {
    await removeBook(slot.slotType, slot.slotIndex);
    setSkillSheet(null);
    await load();
  };

  if (!loaded) return <Spinner size="l" style={{ margin: '40px auto' }} />;

  return (
    <>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, padding: '0 16px' }}>
        <div style={boxStyle}>
          <div style={{ fontWeight: 600, marginBottom: 8 }}>Инвентарь {inventory.length}/10</div>
          {inventory.length === 0 && <div style={labelStyle}>Пусто</div>}
          {inventory.map((inv) => (
            <div key={inv.id} style={{ marginBottom: 4, cursor: 'pointer' }}
                 onClick={() => setSheet({ item: inv.item, source: 'inventory' })}>
              <ItemIcon item={inv.item} bookSlotType={bookSlotType(inv.item)} size={34} /> {inv.item.name}{' '}
              {inv.quantity > 1 && <span style={labelStyle}>×{inv.quantity}</span>}
            </div>
          ))}
        </div>

        <div style={boxStyle}>
          <div style={{ fontWeight: 600, marginBottom: 8 }}>Экипировка</div>
          {[...equipment]
            .sort((a, b) => SLOT_ORDER.indexOf(a.slot) - SLOT_ORDER.indexOf(b.slot))
            .map((eq) => (
              <div key={eq.slot} style={{ marginBottom: 4, cursor: 'pointer' }}
                   onClick={() => setEquipSheet({ slot: eq.slot, item: eq.item })}>
                {SLOT_NAMES[eq.slot] ?? eq.slot}:{' '}
                <span style={labelStyle}>
                  {eq.item ? (
                    <>
                      <ItemIcon item={eq.item} bookSlotType={bookSlotType(eq.item)} size={28} /> {eq.item.name}
                    </>
                  ) : '—'}
                </span>
              </div>
            ))}
          <div style={{ fontWeight: 600, margin: '8px 0' }}>Навыки</div>
          {skills.map((s) => (
            <div key={`${s.slot_type}-${s.slot_index}`} style={{ marginBottom: 4, cursor: 'pointer' }}
                 onClick={() => setSkillSheet({ slotType: s.slot_type, slotIndex: s.slot_index, skill: s.skill })}>
              {s.slot_type === 'active' ? 'Акт.' : 'Пас.'} {s.slot_index + 1}:{' '}
              <span style={labelStyle}>
                {s.skill ? (
                  <>
                    <ItemIcon iconKey={s.slot_type === 'active' ? 'book_active' : 'book_passive'} size={28} /> {s.skill.name}
                  </>
                ) : '—'}
              </span>
            </div>
          ))}
        </div>
      </div>

      {notice && (
        <div style={{ margin: '8px 16px 0', padding: '8px 12px', borderRadius: 8, background: 'var(--vkui--color_background_secondary)' }}>
          {notice}
        </div>
      )}

      {sheet && (
        <Alert
          usePortal
          actionsLayout="vertical"
          actionsAlign="center"
          title={(
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
              <ItemIcon item={sheet.item} bookSlotType={bookSlotType(sheet.item)} size={34} />
              {sheet.item.name}
            </span>
          )}
          description={sheet.item.description || 'Нет описания'}
          actions={[
            ...(sheet.source === 'inventory' && sheet.item.effects?.permanent_stat
              ? PERMANENT_STAT_OPTIONS.map(([stat, label]) => ({
                  title: `Съесть: ${label} +1`,
                  mode: 'default' as const,
                  autoCloseDisabled: true,
                  action: (args?: { close?: () => void }) => { void consumeInventoryItem(sheet, stat); args?.close?.(); },
                }))
              : []),
            ...(sheet.source === 'inventory' && sheet.item.type === 'consumable' && !sheet.item.effects?.permanent_stat
              ? [{ title: 'Использовать', mode: 'default' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { void consumeInventoryItem(sheet); args?.close?.(); } }]
              : []),
            ...(sheet.source === 'inventory' && sheet.item.key === 'beast_core' && beastCoresCount >= 50
              ? [{ title: 'Переплавить 50 ядер (шанс 30%)', mode: 'default' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { void smeltBeastCores(); args?.close?.(); } }]
              : []),
            ...(sheet.source === 'inventory' && (TYPE_TO_SLOT[sheet.item.type] || sheet.item.type === 'book')
              ? [{ title: 'Экипировать', mode: 'default' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { void equip(sheet); args?.close?.(); } }]
              : []),
            ...(sheet.source === 'inventory'
              ? [
                  { title: 'Продать', mode: 'default' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { void sell(sheet); args?.close?.(); } },
                  { title: 'Выбросить', mode: 'destructive' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { void drop(sheet); args?.close?.(); } },
                ]
              : []),
            ...(sheet.source === 'equipment'
              ? [{ title: 'Снять', mode: 'default' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { void unequip(sheet); args?.close?.(); } }]
              : []),
            { title: 'Отмена', mode: 'cancel' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { args?.close?.(); } },
          ]}
          onClose={() => setSheet(null)}
          onClosed={() => {}}
        />
      )}

      {skillSheet && (
        <Alert
          usePortal
          actionsLayout="vertical"
          actionsAlign="center"
          title={skillSheet.skill ? (
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
              <ItemIcon iconKey={skillSheet.slotType === 'active' ? 'book_active' : 'book_passive'} size={28} />
              {skillSheet.skill.name}
            </span>
          ) : `${skillSheet.slotType === 'active' ? 'Активный' : 'Пассивный'} слот ${skillSheet.slotIndex + 1}`}
          description={skillSheet.skill ? (skillSheet.skill.description || 'Нет описания') : 'Пустой слот'}
          actions={[
            ...(skillSheet.skill
              ? [{ title: 'Вынуть', mode: 'default' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { void removeSkillBook(skillSheet); args?.close?.(); } }]
              : inventory
                  .filter((i) => i.item.type === 'book' && bookSlotType(i.item) === skillSheet.slotType)
                  .map((i) => ({
                    title: i.item.name,
                    mode: 'default' as const,
                    autoCloseDisabled: true,
                    action: (args?: { close?: () => void }) => { void insertSkillBook(skillSheet, i.item.id); args?.close?.(); },
                  }))),
            { title: 'Отмена', mode: 'cancel' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { args?.close?.(); } },
          ]}
          onClose={() => setSkillSheet(null)}
          onClosed={() => {}}
        />
      )}

      {equipSheet && (
        <Alert
          usePortal
          actionsLayout="vertical"
          actionsAlign="center"
          title={`${SLOT_NAMES[equipSheet.slot] ?? equipSheet.slot}${equipSheet.item ? `: ${equipSheet.item.name}` : ''}`}
          description={equipSheet.item ? (equipSheet.item.description || 'Нет описания') : 'Пустой слот'}
          actions={[
            ...(equipSheet.item
              ? [{ title: 'Снять', mode: 'default' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { void unequipItem(equipSheet.slot); setEquipSheet(null); args?.close?.(); void load(); onChanged(); } }]
              : inventory
                  .filter((i) => i.item.type === SLOT_TO_TYPE[equipSheet.slot])
                  .map((i) => ({
                    title: i.item.name,
                    mode: 'default' as const,
                    autoCloseDisabled: true,
                    action: (args?: { close?: () => void }) => { void equipToSlot(equipSheet.slot, i.item.id); args?.close?.(); },
                  }))),
            { title: 'Отмена', mode: 'cancel' as const, autoCloseDisabled: true, action: (args?: { close?: () => void }) => { args?.close?.(); } },
          ]}
          onClose={() => setEquipSheet(null)}
          onClosed={() => {}}
        />
      )}
    </>
  );
}
