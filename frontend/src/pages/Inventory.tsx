import { useEffect, useState } from 'react';
import { Alert, Spinner } from '@vkontakte/vkui';
import { dropItem, equipItem, fetchInventory, fetchSkills, sellItem, unequipItem } from '../api';
import type { EquipmentOut, InventoryItemOut, ItemOut, SkillSlotOut } from '../api';

const SLOT_NAMES: Record<string, string> = {
  weapon: 'Оружие', head: 'Голова', body: 'Тело', legs: 'Ноги',
  feet: 'Обувь', hands: 'Руки', necklace: 'Ожерелье', ring1: 'Кольцо', ring2: 'Кольцо',
};

const ITEM_ICONS: Record<string, string> = {
  weapon: '⚔️', armor_head: '🪖', armor_body: '🥋', armor_legs: '👖',
  armor_feet: '🥾', armor_hands: '🧤', necklace: '📿', ring: '💍',
  consumable: '🧪', artifact: '✨',
};

const TYPE_TO_SLOT: Record<string, string> = {
  weapon: 'weapon', armor_head: 'head', armor_body: 'body', armor_legs: 'legs',
  armor_feet: 'feet', armor_hands: 'hands', necklace: 'necklace', ring: 'ring1',
};

const boxStyle = { background: 'var(--vkui--color_background_secondary)', borderRadius: 12, padding: 12 } as const;
const labelStyle = { color: 'var(--vkui--color_text_secondary)', fontSize: 13 } as const;

type SheetState = { item: ItemOut; source: 'inventory' | 'equipment'; slot?: string } | null;

export default function Inventory({ onChanged }: { onChanged: () => void }) {
  const [inventory, setInventory] = useState<InventoryItemOut[]>([]);
  const [equipment, setEquipment] = useState<EquipmentOut[]>([]);
  const [skills, setSkills] = useState<SkillSlotOut[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [sheet, setSheet] = useState<SheetState>(null);

  const load = async () => {
    const [inv, sk] = await Promise.all([fetchInventory(), fetchSkills()]);
    setInventory(inv.inventory);
    setEquipment(inv.equipment);
    setSkills(sk.slots);
  };

  useEffect(() => {
    load().finally(() => setLoaded(true));
  }, []);

  const equip = async (s: SheetState) => {
    if (!s) return;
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
              {ITEM_ICONS[inv.item.type] ?? '📦'} {inv.item.name}{' '}
              {inv.quantity > 1 && <span style={labelStyle}>×{inv.quantity}</span>}
            </div>
          ))}
        </div>

        <div style={boxStyle}>
          <div style={{ fontWeight: 600, marginBottom: 8 }}>Экипировка</div>
          {equipment.map((eq) => (
            <div key={eq.slot} style={{ marginBottom: 4, cursor: 'pointer' }}
                 onClick={() => eq.item && setSheet({ item: eq.item, source: 'equipment', slot: eq.slot })}>
              {SLOT_NAMES[eq.slot] ?? eq.slot}:{' '}
              <span style={labelStyle}>{eq.item ? `${ITEM_ICONS[eq.item.type] ?? '📦'} ${eq.item.name}` : '—'}</span>
            </div>
          ))}
          <div style={{ fontWeight: 600, margin: '8px 0' }}>Навыки</div>
          {skills.map((s) => (
            <div key={`${s.slot_type}-${s.slot_index}`} style={{ marginBottom: 4 }}>
              {s.slot_type === 'active' ? 'Акт.' : 'Пас.'} {s.slot_index + 1}:{' '}
              <span style={labelStyle}>{s.skill ? `📕 ${s.skill.name}` : '—'}</span>
            </div>
          ))}
        </div>
      </div>

      {sheet && (
        <Alert
          usePortal
          actionsLayout="vertical"
          actionsAlign="center"
          title={`${ITEM_ICONS[sheet.item.type] ?? '📦'} ${sheet.item.name}`}
          description={sheet.item.description || 'Нет описания'}
          actions={[
            ...(sheet.source === 'inventory' && TYPE_TO_SLOT[sheet.item.type]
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
    </>
  );
}