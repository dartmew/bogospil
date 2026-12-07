import { useEffect, useState } from 'react';
import { Div, Spinner } from '@vkontakte/vkui';
import { fetchInventory, fetchSkills } from '../api';
import type { EquipmentOut, InventoryItemOut, SkillSlotOut } from '../api';

const SLOT_NAMES: Record<string, string> = {
  weapon: 'Оружие', head: 'Голова', body: 'Тело', legs: 'Ноги',
  feet: 'Обувь', hands: 'Руки', necklace: 'Ожерелье', ring1: 'Кольцо', ring2: 'Кольцо',
};

const ITEM_ICONS: Record<string, string> = {
  weapon: '⚔️',
  armor_head: '🪖',
  armor_body: '🥋',
  armor_legs: '👖',
  armor_feet: '🥾',
  armor_hands: '🧤',
  necklace: '📿',
  ring: '💍',
  consumable: '🧪',
  artifact: '✨',
};

const boxStyle = {
  background: 'var(--vkui--color_background_secondary)',
  borderRadius: 12,
  padding: 12,
} as const;

const labelStyle = { color: 'var(--vkui--color_text_secondary)', fontSize: 13 } as const;

export default function Inventory() {
  const [inventory, setInventory] = useState<InventoryItemOut[]>([]);
  const [equipment, setEquipment] = useState<EquipmentOut[]>([]);
  const [skills, setSkills] = useState<SkillSlotOut[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    Promise.all([fetchInventory(), fetchSkills()])
      .then(([inv, sk]) => {
        setInventory(inv.inventory);
        setEquipment(inv.equipment);
        setSkills(sk.slots);
      })
      .finally(() => setLoaded(true));
  }, []);

  if (!loaded) return <Spinner size="l" style={{ margin: '40px auto' }} />;

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, padding: '0 16px' }}>
      {/* Инвентарь */}
      <div style={boxStyle}>
        <div style={{ fontWeight: 600, marginBottom: 8 }}>Инвентарь {inventory.length}/10</div>
        {inventory.length === 0 && <div style={labelStyle}>Пусто</div>}
        {inventory.map((inv) => (
          <div key={inv.id} style={{ marginBottom: 4 }}>
            {ITEM_ICONS[inv.item.type] ?? '📦'} {inv.item.name}{' '}
            <span style={labelStyle}>×{inv.quantity}</span>
          </div>
        ))}
      </div>

      {/* Экипировка + навыки */}
      <div style={boxStyle}>
        <div style={{ fontWeight: 600, marginBottom: 8 }}>Экипировка</div>
        {equipment.map((eq) => (
          <div key={eq.slot} style={{ marginBottom: 4 }}>
            {SLOT_NAMES[eq.slot] ?? eq.slot}:{' '}
            <span style={labelStyle}>
              {eq.item ? `${ITEM_ICONS[eq.item.type] ?? '📦'} ${eq.item.name}` : '—'}
            </span>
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
  );
}