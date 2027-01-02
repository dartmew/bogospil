import type { KeyboardEvent, PointerEvent } from 'react';
import type { InventoryItemOut, ItemOut } from '../api';
import { ItemIcon } from './ItemIcon';

interface SpatialRingProps {
  inventory: InventoryItemOut[];
  capacity?: number;
  bookSlotType: (item: ItemOut) => string | null;
  draggedItemId: number | null;
  dropState: 'idle' | 'valid' | 'invalid';
  busy: boolean;
  onItemPointerDown: (event: PointerEvent<HTMLDivElement>, item: ItemOut) => void;
  onItemPointerMove: (event: PointerEvent<HTMLDivElement>) => void;
  onItemPointerUp: (event: PointerEvent<HTMLDivElement>) => void;
  onItemPointerCancel: (event: PointerEvent<HTMLDivElement>) => void;
  onItemActivate: (entry: InventoryItemOut) => void;
  onItemClick: (entry: InventoryItemOut) => void;
}

function RingSigil() {
  return (
    <svg className="ring-sigil" viewBox="0 0 68 68" aria-hidden="true">
      <defs>
        <radialGradient id="ring-core" cx="38%" cy="35%" r="75%">
          <stop offset="0" stopColor="#f9fffa"/>
          <stop offset=".48" stopColor="#93d7c3"/>
          <stop offset="1" stopColor="#2f807b"/>
        </radialGradient>
      </defs>
      <circle cx="34" cy="34" r="29" fill="rgba(255,255,255,.30)" stroke="#4a8179" strokeOpacity=".5" strokeWidth="1.2"/>
      <circle cx="34" cy="34" r="24" fill="none" stroke="#436d68" strokeWidth="4.2" strokeDasharray="35 8 16 10" strokeLinecap="round"/>
      <circle cx="34" cy="34" r="18.5" fill="none" stroke="#a37e4f" strokeOpacity=".78" strokeWidth="1.5"/>
      <path d="M34 24.5 41.7 34 34 43.5 26.3 34Z" fill="url(#ring-core)" stroke="#234c4d" strokeWidth="1.2"/>
      <path d="M34 24.5V43.5M26.3 34H41.7" fill="none" stroke="#e8fff5" strokeOpacity=".55" strokeWidth=".8"/>
      <path d="M9 18a29 29 0 0 1 12-12M47 2a29 29 0 0 1 12 12M59 50a29 29 0 0 1-12 12" fill="none" stroke="#3b766e" strokeOpacity=".55" strokeWidth="1.2" strokeLinecap="round"/>
    </svg>
  );
}

export function SpatialRing({
  inventory,
  capacity = 10,
  bookSlotType,
  draggedItemId,
  dropState,
  busy,
  onItemPointerDown,
  onItemPointerMove,
  onItemPointerUp,
  onItemPointerCancel,
  onItemActivate,
  onItemClick,
}: SpatialRingProps) {
  const emptyCount = Math.max(0, capacity - inventory.length);
  const columns = capacity > 10 && capacity % 4 === 0 ? 4 : 5;
  const className = [
    'ring-panel',
    draggedItemId !== null ? 'is-drag-source' : '',
    dropState !== 'idle' ? `is-drop-${dropState}` : '',
    busy ? 'is-busy' : '',
  ].filter(Boolean).join(' ');

  return (
    <section className={className} data-ring-dropzone="true" aria-labelledby="ring-title">
      <header className="ring-head">
        <RingSigil />
        <div>
          <div className="panel-eyebrow">Свёрнутое пространство</div>
          <h2 id="ring-title" className="ring-title">Пространственное кольцо</h2>
          <div className="ring-subtitle">Вместимость <strong>{inventory.length} / {capacity}</strong></div>
        </div>
      </header>

      <div
        className="ring-grid"
        style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
        aria-label="Содержимое пространственного кольца"
      >
        {inventory.map((entry) => {
          const item = entry.item;
          const isDragging = draggedItemId === item.id;
          return (
            <div
              key={entry.id}
              role="button"
              tabIndex={0}
              className={`ring-cell is-filled${isDragging ? ' is-drag-source' : ''}`}
              data-inventory-item={item.id}
              title={`${item.name}${entry.quantity > 1 ? ` ×${entry.quantity}` : ''}`}
              aria-label={`${item.name}${entry.quantity > 1 ? `, ${entry.quantity} шт.` : ''}. Нажми, чтобы открыть описание. Для перетаскивания задержи палец или потяни мышью.`}
              onPointerDown={(event) => onItemPointerDown(event, item)}
              onPointerMove={onItemPointerMove}
              onPointerUp={onItemPointerUp}
              onPointerCancel={onItemPointerCancel}
              onClick={() => onItemClick(entry)}
              onKeyDown={(event: KeyboardEvent<HTMLDivElement>) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  onItemActivate(entry);
                }
              }}
              onContextMenu={(event) => event.preventDefault()}
            >
              <span className="ring-cell__icon">
                <ItemIcon item={item} bookSlotType={bookSlotType(item)} size={64} />
              </span>
              {entry.quantity > 1 && <span className="ring-cell__qty">×{entry.quantity}</span>}
            </div>
          );
        })}
        {Array.from({ length: emptyCount }).map((_, index) => (
          <div key={`empty-${index}`} className="ring-cell is-empty" aria-hidden="true">
            <span className="ring-cell__empty-mark" />
          </div>
        ))}
      </div>

      <p className="ring-hint">
        Потяни предмет на силуэт, чтобы надеть его. Чтобы снять — перетащи обратно в кольцо.
        На телефоне удерживай предмет около 0,4 секунды. Короткий тап открывает описание.
      </p>
    </section>
  );
}
