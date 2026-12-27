import type { KeyboardEvent, PointerEvent, ReactNode } from 'react';
import type { EquipmentOut, ItemOut } from '../api';
import { DOLL_SLOTS, equippedMap, type EquipmentSlotDef } from '../equipmentSlots';
import { ItemIcon } from './ItemIcon';

interface EquipmentDollProps {
  equipment: EquipmentOut[];
  children?: ReactNode;
  highlightedSlot: string | null;
  highlightedSlotValid: boolean;
  draggedSlot: string | null;
  onSlotPointerDown: (event: PointerEvent<HTMLDivElement>, slot: EquipmentSlotDef, item: ItemOut | null) => void;
  onSlotPointerMove: (event: PointerEvent<HTMLDivElement>) => void;
  onSlotPointerUp: (event: PointerEvent<HTMLDivElement>) => void;
  onSlotPointerCancel: (event: PointerEvent<HTMLDivElement>) => void;
  onSlotActivate: (slot: EquipmentSlotDef, item: ItemOut | null) => void;
}

export function EquipmentDoll({
  equipment,
  children,
  highlightedSlot,
  highlightedSlotValid,
  draggedSlot,
  onSlotPointerDown,
  onSlotPointerMove,
  onSlotPointerUp,
  onSlotPointerCancel,
  onSlotActivate,
}: EquipmentDollProps) {
  const items = equippedMap(equipment);
  const filled = Object.values(items).filter(Boolean).length;

  return (
    <section className="doll-panel" aria-labelledby="doll-title">
      <header className="doll-head">
        <div>
          <div className="panel-eyebrow">Облачение на теле</div>
          <h2 id="doll-title" className="doll-title">Экипировка</h2>
        </div>
        <div className="doll-counter" aria-label={`Занято слотов: ${filled} из 10`}>
          <span>{filled}</span><small>/ 10</small>
        </div>
      </header>

      <div className="doll-stage">
        <img
          className="doll-backdrop"
          src={`${import.meta.env.BASE_URL}art/hero-backdrop.jpg`}
          alt=""
          aria-hidden="true"
          draggable={false}
        />
        <img
          className="doll-art"
          src={`${import.meta.env.BASE_URL}art/cultivator-silhouette.svg`}
          alt="Героический безликий силуэт культиватора на фоне облаков и гор"
          draggable={false}
        />

        {DOLL_SLOTS.map((slot) => {
          const item = slot.reserved ? null : items[slot.key] ?? null;
          const isTarget = highlightedSlot === slot.key;
          const isSource = draggedSlot === slot.key;
          const classNames = [
            'doll-slot',
            item ? 'is-filled' : 'is-empty',
            slot.reserved ? 'is-reserved' : '',
            isSource ? 'is-drag-source' : '',
            isTarget ? (highlightedSlotValid ? 'is-drop-valid' : 'is-drop-invalid') : '',
          ].filter(Boolean).join(' ');

          const ariaLabel = slot.reserved
            ? 'Техника культивации. Отдельный слот зарезервирован для будущей техники культивации; пока пуст.'
            : item
              ? `${slot.label}: ${item.name}. Нажми, чтобы открыть описание или снять предмет; для снятия перетащи его в пространственное кольцо.`
              : `${slot.label}: пусто. Нажми, чтобы выбрать предмет из пространственного кольца.`;

          return (
            <div
              key={slot.key}
              role="button"
              tabIndex={0}
              data-equip-slot={slot.key}
              aria-label={ariaLabel}
              title={slot.reserved ? 'Техника культивации — слот пока зарезервирован' : `${slot.label}: ${item?.name ?? 'пусто'}`}
              className={classNames}
              style={{ left: `${slot.x}%`, top: `${slot.y}%` }}
              onPointerDown={(event) => onSlotPointerDown(event, slot, item)}
              onPointerMove={onSlotPointerMove}
              onPointerUp={onSlotPointerUp}
              onPointerCancel={onSlotPointerCancel}
              onClick={!item && !slot.reserved ? () => onSlotActivate(slot, null) : undefined}
              onKeyDown={(event: KeyboardEvent<HTMLDivElement>) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  onSlotActivate(slot, item);
                }
              }}
              onContextMenu={(event) => event.preventDefault()}
            >
              <span className="doll-slot__icon">
                {item ? (
                  <ItemIcon item={item} size={52} />
                ) : (
                  <span className="doll-slot__glyph" aria-hidden="true">{slot.glyph}</span>
                )}
              </span>
              <span className="doll-slot__caption">{slot.shortLabel}</span>
            </div>
          );
        })}
      </div>

      <div className="doll-legend">
        <span className="doll-legend__dot" />
        Перетаскивай предметы на силуэт и обратно в кольцо
      </div>

      {children && <section className="doll-techniques" aria-labelledby="skills-title">{children}</section>}
    </section>
  );
}
