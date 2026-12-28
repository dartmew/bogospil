import type { ItemOut } from '../api';

const ITEM_ICON_KEYS = new Set([
  'sword_t1', 'sword_t2', 'body_t1', 'body_t2', 'potion_hp', 'potion_hp_t2', 'antidote',
  'beast_core', 'heavenly_core', 'meat', 'perennial_seed',
  'herb_spirit_grass', 'herb_blood_root', 'herb_moonflower', 'moon_dew',
  'seal_guard', 'seal_silence', 'dagger_t1', 'club_t1', 'greatsword_t1', 'arcane_t1',
  'book_active', 'book_passive', 'book_page_active', 'book_page_passive',
]);

const TYPE_FALLBACK_ICONS: Record<string, string> = {
  weapon: '⚔️', armor_head: '🪖', armor_body: '🥋', armor_legs: '👖',
  armor_feet: '🥾', armor_hands: '🧤', necklace: '📿', ring: '💍',
  consumable: '🧪', artifact: '✨', book: '📕', material: '📦', seal: '🧿',
  cultivation_technique: '☯️',
};

const CULTIVATION_GLYPHS: Record<string, string> = {
  cult_heavenly_blade: '剑',
  cult_wind_shadow: '影',
  cult_immovable_rock: '山',
  cult_heart_flame: '焰',
  cult_qi_circulation: '气',
};

function bookIconKey(slotType: string | null | undefined): string | null {
  if (slotType === 'active') return 'book_active';
  if (slotType === 'passive') return 'book_passive';
  return null;
}

interface ItemIconProps {
  item?: ItemOut | null;
  iconKey?: string | null;
  bookSlotType?: string | null;
  size?: number;
}

export function ItemIcon({ item, iconKey, bookSlotType = null, size = 32 }: ItemIconProps) {
  let key = iconKey ?? null;
  if (!key && item) {
    key = item.type === 'book' ? bookIconKey(bookSlotType) : (ITEM_ICON_KEYS.has(item.key) ? item.key : null);
  }

  if (key) {
    return (
      <img
        src={`${import.meta.env.BASE_URL}items/${key}.png`}
        alt=""
        width={size}
        height={size}
        style={{ width: size, height: size, objectFit: 'contain', verticalAlign: 'middle', flexShrink: 0 }}
      />
    );
  }

  if (!item) return null;
  if (item.type === 'cultivation_technique' && CULTIVATION_GLYPHS[item.key]) {
    return (
      <span
        aria-hidden="true"
        style={{
          color: '#f1d99e',
          fontFamily: '"STKaiti", KaiTi, "SimSun", "Times New Roman", serif',
          fontSize: size * 0.86,
          fontWeight: 700,
          lineHeight: 1,
          textShadow: '0 0 12px rgba(231, 191, 113, 0.38), 0 2px 2px rgba(0, 0, 0, 0.4)',
        }}
      >
        {CULTIVATION_GLYPHS[item.key]}
      </span>
    );
  }
  const fallback = item.type === 'book'
    ? (bookSlotType === 'passive' ? '📗' : '📕')
    : (TYPE_FALLBACK_ICONS[item.type] ?? '📦');

  return (
    <span aria-hidden="true" style={{ fontSize: size * 0.8, lineHeight: 1, verticalAlign: 'middle' }}>
      {fallback}
    </span>
  );
}
