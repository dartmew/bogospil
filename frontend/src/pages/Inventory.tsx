import { useCallback, useEffect, useRef, useState } from 'react';
import type { KeyboardEvent as ReactKeyboardEvent, PointerEvent as ReactPointerEvent } from 'react';
import { Alert, Spinner } from '@vkontakte/vkui';
import {
  dropItem, equipItem, fetchInventory, fetchSkillCatalog, fetchSkills,
  insertBook, removeBook, unequipItem, useItem as consumeItemRequest,
} from '../api';
import type { EquipmentOut, InventoryItemOut, ItemOut, SkillOut, SkillSlotOut } from '../api';
import { EquipmentDoll } from '../components/EquipmentDoll';
import { ItemIcon } from '../components/ItemIcon';
import { SpatialRing } from '../components/SpatialRing';
import {
  autoEquipError, CULTIVATION_LEVEL_REQUIRED, equippedMap, equipError, preferredEquipSlot, slotDef, unequipError,
  type EquipmentSlotDef,
} from '../equipmentSlots';

type ItemSheetState = InventoryItemOut | null;
type SkillSheetState = { slotType: string; slotIndex: number; skill: SkillOut | null } | null;
type EquipSheetState = { slot: string; item: ItemOut | null } | null;

type DragSource =
  | { kind: 'inventory'; entry: InventoryItemOut; item: ItemOut }
  | { kind: 'equipment'; slot: string; item: ItemOut };

type DropTarget = { kind: 'slot'; slot: string } | { kind: 'ring' };

interface DragSession {
  pointerId: number;
  pointerType: string;
  source: DragSource;
  startX: number;
  startY: number;
  x: number;
  y: number;
  active: boolean;
  moved: boolean;
  target: DropTarget | null;
  dropError: string | null;
}

type NoticeKind = 'ok' | 'error' | 'info';
interface Notice { kind: NoticeKind; text: string }

const PERMANENT_STAT_OPTIONS = [
  ['strength', 'Сила'],
  ['agility', 'Ловкость'],
  ['endurance', 'Выносливость'],
  ['concentration', 'Концентрация'],
] as const;

const LONG_PRESS_MS = 400;

function errorText(error: unknown): string {
  return error instanceof Error && error.message ? error.message : 'Не удалось выполнить действие.';
}

export default function Inventory({ onChanged, playerLevel }: { onChanged: () => void; playerLevel: number }) {
  const [inventory, setInventory] = useState<InventoryItemOut[]>([]);
  const [equipment, setEquipment] = useState<EquipmentOut[]>([]);
  const [capacity, setCapacity] = useState(10);
  const [skills, setSkills] = useState<SkillSlotOut[]>([]);
  const [catalog, setCatalog] = useState<SkillOut[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [itemSheet, setItemSheet] = useState<ItemSheetState>(null);
  const [skillSheet, setSkillSheet] = useState<SkillSheetState>(null);
  const [equipSheet, setEquipSheet] = useState<EquipSheetState>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const noticeTimer = useRef<number | null>(null);

  const [dragView, setDragView] = useState<DragSession | null>(null);
  const sessionRef = useRef<DragSession | null>(null);
  const longPressTimer = useRef<number | null>(null);
  // После drag/отменённого касания гасим синтетический click, чтобы не открыть меню поверх перетаскивания.
  const suppressClickUntilRef = useRef(0);
  const pendingTapTimer = useRef<number | null>(null);
  const pendingTapSourceRef = useRef<DragSource | null>(null);

  const suppressNextClick = () => {
    suppressClickUntilRef.current = performance.now() + 700;
  };

  const isClickSuppressed = () => performance.now() < suppressClickUntilRef.current;

  const clearPendingTap = () => {
    if (pendingTapTimer.current !== null) {
      window.clearTimeout(pendingTapTimer.current);
      pendingTapTimer.current = null;
    }
    pendingTapSourceRef.current = null;
  };

  const items = equippedMap(equipment);
  const itemsRef = useRef(items);
  useEffect(() => {
    itemsRef.current = items;
  }, [items]);

  const notify = (kind: NoticeKind, text: string) => {
    if (noticeTimer.current !== null) {
      window.clearTimeout(noticeTimer.current);
      noticeTimer.current = null;
    }
    setNotice({ kind, text });
    noticeTimer.current = window.setTimeout(() => {
      setNotice(null);
      noticeTimer.current = null;
    }, kind === 'error' ? 5200 : 3400);
  };

  const load = async (): Promise<boolean> => {
    try {
      const [inv, sk, cat] = await Promise.all([fetchInventory(), fetchSkills(), fetchSkillCatalog()]);
      setInventory(inv.inventory);
      setEquipment(inv.equipment);
      setCapacity(inv.capacity);
      setSkills(sk.slots);
      setCatalog(cat.skills);
      setLoadError(null);
      return true;
    } catch (error) {
      setLoadError(errorText(error));
      return false;
    }
  };

  useEffect(() => {
    void load().finally(() => setLoaded(true));
    const refreshWhenVisible = () => {
      if (document.visibilityState === 'visible') void load();
    };
    document.addEventListener('visibilitychange', refreshWhenVisible);
    return () => {
      document.removeEventListener('visibilitychange', refreshWhenVisible);
      if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current);
      if (pendingTapTimer.current !== null) window.clearTimeout(pendingTapTimer.current);
    };
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle('is-item-dragging', Boolean(dragView?.active));
    return () => document.documentElement.classList.remove('is-item-dragging');
  }, [dragView?.active]);

  const bookSlotType = (item: ItemOut): string | null => {
    const skillId = item.effects?.skill_id as number | undefined;
    if (!skillId) return null;
    return catalog.find((c) => c.id === skillId)?.slot_type ?? null;
  };

  /** Возвращает, что находится под курсором/пальцем и можно ли туда уронить предмет. */
  const resolveDrop = useCallback((session: DragSession): { target: DropTarget | null; error: string | null } => {
    const element = document.elementFromPoint(session.x, session.y);
    if (!element) return { target: null, error: null };

    const slotElement = element.closest<HTMLElement>('[data-equip-slot]');
    if (slotElement?.dataset.equipSlot) {
      const slot = slotElement.dataset.equipSlot;
      if (session.source.kind === 'inventory') {
        return {
          target: { kind: 'slot', slot },
          error: equipError(session.source.item, slot, itemsRef.current, playerLevel),
        };
      }
      if (slot === session.source.slot) return { target: null, error: null };
      return {
        target: { kind: 'slot', slot },
        error: 'Сначала сними предмет в кольцо, потом надень его в другой слот.',
      };
    }

    if (element.closest('[data-ring-dropzone]')) {
      if (session.source.kind === 'equipment') {
        return {
          target: { kind: 'ring' },
          error: unequipError(session.source.slot, itemsRef.current),
        };
      }
      return { target: null, error: null };
    }

    return { target: null, error: null };
  }, [playerLevel]);

  const clearLongPress = () => {
    if (longPressTimer.current !== null) {
      window.clearTimeout(longPressTimer.current);
      longPressTimer.current = null;
    }
  };

  const endDragSession = () => {
    clearLongPress();
    sessionRef.current = null;
    setDragView(null);
  };

  const beginPress = (event: ReactPointerEvent<HTMLDivElement>, source: DragSource) => {
    if (busy || sessionRef.current) return;
    if (event.pointerType === 'mouse' && event.button !== 0) return;

    clearPendingTap();
    const pressTarget = event.currentTarget;
    const session: DragSession = {
      pointerId: event.pointerId,
      pointerType: event.pointerType,
      source,
      startX: event.clientX,
      startY: event.clientY,
      x: event.clientX,
      y: event.clientY,
      active: false,
      moved: false,
      target: null,
      dropError: null,
    };
    sessionRef.current = session;
    clearLongPress();

    if (event.pointerType !== 'mouse') {
      // На touch не захватываем указатель заранее: короткий тап должен штатно дойти до onClick.
      longPressTimer.current = window.setTimeout(() => {
        const current = sessionRef.current;
        if (!current || current.pointerId !== session.pointerId || current.active) return;
        current.active = true;
        current.x = current.startX;
        current.y = current.startY;
        const result = resolveDrop(current);
        current.target = result.target;
        current.dropError = result.error;
        setDragView({ ...current });
        try {
          pressTarget.setPointerCapture(current.pointerId);
        } catch {
          // Указатель уже мог быть отпущен или захвачен неявно — drag всё равно продолжится.
        }
      }, LONG_PRESS_MS);
      return;
    }

    pressTarget.setPointerCapture(event.pointerId);
  };

  const handlePointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const session = sessionRef.current;
    if (!session || session.pointerId !== event.pointerId) return;

    const distance = Math.hypot(event.clientX - session.startX, event.clientY - session.startY);
    if (!session.active) {
      if (session.pointerType === 'mouse') {
        if (distance < 4) return;
        clearLongPress();
        session.active = true;
        session.moved = true;
      } else if (distance > 6) {
        // До срабатывания удержания движение отменяет возможный drag и возможный тап.
        clearPendingTap();
        suppressNextClick();
        endDragSession();
        return;
      } else {
        return;
      }
    } else if (distance > 6) {
      session.moved = true;
    }

    event.preventDefault();
    session.x = event.clientX;
    session.y = event.clientY;
    const result = resolveDrop(session);
    session.target = result.target;
    session.dropError = result.error;
    setDragView({ ...session });
  };

  const openPressedSource = (source: DragSource) => {
    if (source.kind === 'inventory') {
      const entry = inventory.find((item) => item.item.id === source.item.id);
      if (entry) setItemSheet(entry);
    } else {
      const def = slotDef(source.slot);
      if (def) openSlot(def, source.item);
    }
  };

  const scheduleTapFallback = (source: DragSource) => {
    // Обычно меню откроет onClick. Если Android WebView не пришлёт click после pointerup,
    // откроем его чуть позже — уже после завершения синтетических событий тапа.
    clearPendingTap();
    pendingTapSourceRef.current = source;
    pendingTapTimer.current = window.setTimeout(() => {
      pendingTapTimer.current = null;
      const pending = pendingTapSourceRef.current;
      pendingTapSourceRef.current = null;
      if (pending) openPressedSource(pending);
    }, 280);
  };

  const handlePointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    const session = sessionRef.current;
    if (!session || session.pointerId !== event.pointerId) return;

    if (!session.active) {
      const distance = Math.hypot(event.clientX - session.startX, event.clientY - session.startY);
      const source = session.source;
      endDragSession();
      if (distance >= 9) {
        suppressNextClick();
        return;
      }
      scheduleTapFallback(source);
      return;
    }

    session.x = event.clientX;
    session.y = event.clientY;
    const result = resolveDrop(session);
    session.target = result.target;
    session.dropError = result.error;
    const wasDragged = session.moved || session.target !== null || session.dropError !== null;
    const finished = { ...session };
    const source = session.source;
    endDragSession();
    if (!wasDragged) {
      // Долгое нажатие без движения — это тоже тап: описание откроется через click или fallback.
      scheduleTapFallback(source);
      return;
    }
    clearPendingTap();
    suppressNextClick();
    void finishDrop(finished);
  };

  const handlePointerCancel = (event: ReactPointerEvent<HTMLDivElement>) => {
    const session = sessionRef.current;
    if (!session || session.pointerId !== event.pointerId) return;
    const source = session.source;
    const wasActive = session.active;
    clearPendingTap();
    endDragSession();
    // Android WebView может отменить pointer-событие пальца, даже если пользователь просто тапнул.
    // Для ещё не начатого drag оставляем шанс открыть описание; для активного перетаскивания — нет.
    if (!wasActive) scheduleTapFallback(source);
  };

  // Если во время drag палец/курсор у края экрана — плавно прокручиваем страницу.
  useEffect(() => {
    if (!dragView?.active) return;
    let raf = 0;
    const tick = () => {
      const session = sessionRef.current;
      if (session?.active) {
        const edge = 76;
        let delta = 0;
        if (session.y < edge) delta = -Math.ceil((edge - session.y) / 6);
        else if (session.y > window.innerHeight - edge) delta = Math.ceil((session.y - (window.innerHeight - edge)) / 6);
        if (delta !== 0) {
          window.scrollBy(0, delta);
          const result = resolveDrop(session);
          session.target = result.target;
          session.dropError = result.error;
          setDragView({ ...session });
        }
        raf = window.requestAnimationFrame(tick);
      }
    };
    raf = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(raf);
  }, [dragView?.active, resolveDrop]);

  const performEquip = async (item: ItemOut, slot: string) => {
    const reason = equipError(item, slot, itemsRef.current, playerLevel);
    if (reason) {
      notify('error', reason);
      return;
    }
    setBusy(true);
    try {
      await equipItem(slot, item.id);
      await load();
      onChanged();
      notify('ok', `${item.name} → ${slotDef(slot)?.label ?? slot}`);
    } catch (error) {
      notify('error', errorText(error));
    } finally {
      setBusy(false);
    }
  };

  const performUnequip = async (slot: string) => {
    const reason = unequipError(slot, itemsRef.current);
    if (reason) {
      notify('error', reason);
      return;
    }
    const item = itemsRef.current[slot];
    if (!item) return;
    setBusy(true);
    try {
      await unequipItem(slot);
      await load();
      onChanged();
      notify('ok', `${item.name} → Пространственное кольцо`);
    } catch (error) {
      notify('error', errorText(error));
    } finally {
      setBusy(false);
    }
  };

  const finishDrop = async (session: DragSession) => {
    if (!session.target) return;
    if (session.dropError) {
      notify('error', session.dropError);
      return;
    }
    if (session.source.kind === 'inventory' && session.target.kind === 'slot') {
      await performEquip(session.source.item, session.target.slot);
    } else if (session.source.kind === 'equipment' && session.target.kind === 'ring') {
      await performUnequip(session.source.slot);
    }
  };

  const handleInventoryPointerDown = (event: ReactPointerEvent<HTMLDivElement>, item: ItemOut) => {
    const entry = inventory.find((candidate) => candidate.item.id === item.id);
    if (!entry) return;
    beginPress(event, { kind: 'inventory', entry, item });
  };

  const openSlot = (slot: EquipmentSlotDef, item: ItemOut | null) => {
    if (slot.cultivation && !item && playerLevel < CULTIVATION_LEVEL_REQUIRED) {
      notify('info', `Техника культивации доступна с ${CULTIVATION_LEVEL_REQUIRED}-й ступени.`);
      return;
    }
    setEquipSheet({ slot: slot.key, item });
  };

  const handleItemClick = (entry: InventoryItemOut) => {
    if (isClickSuppressed()) {
      suppressClickUntilRef.current = 0;
      return;
    }
    clearPendingTap();
    setItemSheet(entry);
  };

  const handleSlotClick = (slot: EquipmentSlotDef, item: ItemOut | null) => {
    if (isClickSuppressed()) {
      suppressClickUntilRef.current = 0;
      return;
    }
    clearPendingTap();
    openSlot(slot, item);
  };

  const handleSlotPointerDown = (event: ReactPointerEvent<HTMLDivElement>, slot: EquipmentSlotDef, item: ItemOut | null) => {
    if (!item) return;
    beginPress(event, { kind: 'equipment', slot: slot.key, item });
  };

  const equipFromSheet = async (item: ItemOut) => {
    const slot = preferredEquipSlot(item, itemsRef.current, playerLevel);
    if (!slot) {
      notify('error', autoEquipError(item, itemsRef.current, playerLevel));
      return;
    }
    await performEquip(item, slot);
  };

  const consumeInventoryItem = async (entry: InventoryItemOut, stat?: string) => {
    setItemSheet(null);
    try {
      await consumeItemRequest(entry.item.id, stat);
      await load();
      onChanged();
    } catch (error) {
      notify('error', errorText(error));
    }
  };

  const dropFromRing = async (entry: InventoryItemOut) => {
    setItemSheet(null);
    try {
      await dropItem(entry.item.id);
      await load();
      onChanged();
    } catch (error) {
      notify('error', errorText(error));
    }
  };

  const equipBook = async (item: ItemOut) => {
    const slotType = bookSlotType(item);
    if (!slotType) return;
    const emptySlot = skills.find((s) => s.slot_type === slotType && !s.skill);
    if (!emptySlot) {
      notify('error', 'Для этой книги нет свободного слота техники.');
      return;
    }
    setItemSheet(null);
    try {
      await insertBook(emptySlot.slot_type, emptySlot.slot_index, item.id);
      await load();
    } catch (error) {
      notify('error', errorText(error));
    }
  };

  const insertSkillBook = async (slot: { slotType: string; slotIndex: number }, itemId: number) => {
    setSkillSheet(null);
    try {
      await insertBook(slot.slotType, slot.slotIndex, itemId);
      await load();
    } catch (error) {
      notify('error', errorText(error));
    }
  };

  const removeSkillBook = async (slot: { slotType: string; slotIndex: number }) => {
    setSkillSheet(null);
    try {
      await removeBook(slot.slotType, slot.slotIndex);
      await load();
    } catch (error) {
      notify('error', errorText(error));
    }
  };

  if (!loaded) return <Spinner size="l" style={{ margin: '40px auto' }} />;

  if (loadError && inventory.length === 0) {
    return (
      <div className="inventory-error" role="alert">
        <div>Не удалось загрузить кольцо и экипировку.</div>
        <div className="inventory-error__detail">{loadError}</div>
        <button
          type="button"
          onClick={() => {
            setLoaded(false);
            void load().finally(() => setLoaded(true));
          }}
        >
          Повторить
        </button>
      </div>
    );
  }

  const drag = dragView?.active ? dragView : null;
  const highlightedSlot = drag?.target?.kind === 'slot' ? drag.target.slot : null;
  const highlightedSlotValid = Boolean(drag && drag.target?.kind === 'slot' && !drag.dropError);
  const draggedSlot = drag?.source.kind === 'equipment' ? drag.source.slot : null;
  const draggedItemId = drag?.source.kind === 'inventory' ? drag.source.item.id : null;
  const ringDropState: 'idle' | 'valid' | 'invalid' = drag?.target?.kind === 'ring'
    ? (drag.dropError ? 'invalid' : 'valid')
    : 'idle';

  const sheetEntry = itemSheet;
  const bookSlot = sheetEntry ? bookSlotType(sheetEntry.item) : null;
  const sheetIsEquipable = Boolean(
    sheetEntry
    && sheetEntry.item.type !== 'book'
    && sheetEntry.item.type !== 'consumable'
    && sheetEntry.item.type !== 'material'
    && sheetEntry.item.type !== 'artifact',
  );

  return (
    <>
      <div className="character-workspace">
        <SpatialRing
          inventory={inventory}
          capacity={capacity}
          bookSlotType={bookSlotType}
          draggedItemId={draggedItemId}
          dropState={ringDropState}
          busy={busy}
          onItemPointerDown={handleInventoryPointerDown}
          onItemPointerMove={handlePointerMove}
          onItemPointerUp={handlePointerUp}
          onItemPointerCancel={handlePointerCancel}
          onItemActivate={setItemSheet}
          onItemClick={handleItemClick}
        />

        <EquipmentDoll
          equipment={equipment}
          highlightedSlot={highlightedSlot}
          highlightedSlotValid={highlightedSlotValid}
          draggedSlot={draggedSlot}
          onSlotPointerDown={handleSlotPointerDown}
          onSlotPointerMove={handlePointerMove}
          onSlotPointerUp={handlePointerUp}
          onSlotPointerCancel={handlePointerCancel}
          onSlotActivate={openSlot}
          onSlotClick={handleSlotClick}
        >
          <header className="skills-head">
            <div>
              <div className="panel-eyebrow">Боевое искусство</div>
              <h2 id="skills-title">Техники</h2>
            </div>
            <div className="skills-hint">Нажми на слот, чтобы вставить или вынуть книгу</div>
          </header>
          <div className="skills-grid">
            {skills.map((slot) => (
              <div
                key={`${slot.slot_type}-${slot.slot_index}`}
                role="button"
                tabIndex={0}
                className={`skill-slot${slot.skill ? ' is-filled' : ''}`}
                onClick={() => setSkillSheet({ slotType: slot.slot_type, slotIndex: slot.slot_index, skill: slot.skill })}
                onKeyDown={(event: ReactKeyboardEvent<HTMLDivElement>) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    setSkillSheet({ slotType: slot.slot_type, slotIndex: slot.slot_index, skill: slot.skill });
                  }
                }}
              >
                <span className="skill-slot__mark">
                  {slot.skill ? (
                    <ItemIcon iconKey={slot.slot_type === 'active' ? 'book_active' : 'book_passive'} size={34} />
                  ) : (
                    <span aria-hidden="true">{slot.slot_type === 'active' ? '技' : '心'}</span>
                  )}
                </span>
                <span className="skill-slot__text">
                  <small>{slot.slot_type === 'active' ? `Активная ${slot.slot_index + 1}` : `Пассивная ${slot.slot_index + 1}`}</small>
                  <strong>{slot.skill ? slot.skill.name : 'Пустой слот'}</strong>
                </span>
              </div>
            ))}
          </div>
        </EquipmentDoll>
      </div>

      {drag && (
        <div
          className={`drag-ghost${drag.dropError && drag.target ? ' is-invalid' : ''}`}
          style={{ left: drag.x, top: drag.y }}
          aria-hidden="true"
        >
          <span className="drag-ghost__icon">
            <ItemIcon item={drag.source.item} bookSlotType={bookSlotType(drag.source.item)} size={72} />
          </span>
          <span className="drag-ghost__name">{drag.source.item.name}</span>
        </div>
      )}

      {notice && (
        <div className={`action-toast is-${notice.kind}`} role={notice.kind === 'error' ? 'alert' : 'status'}>
          {notice.text}
        </div>
      )}

      {sheetEntry && (
        <Alert
          usePortal
          actionsLayout="vertical"
          actionsAlign="center"
          title={(
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
              <ItemIcon item={sheetEntry.item} bookSlotType={bookSlot} size={34} />
              {sheetEntry.item.name}
              {sheetEntry.quantity > 1 && <span style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>×{sheetEntry.quantity}</span>}
            </span>
          )}
          description={sheetEntry.item.description || 'Нет описания'}
          actions={[
            ...(sheetEntry.item.effects?.permanent_stat
              ? PERMANENT_STAT_OPTIONS.map(([stat, label]) => ({
                  title: `Съесть: ${label} +1`,
                  mode: 'default' as const,
                  autoCloseDisabled: true,
                  action: () => { void consumeInventoryItem(sheetEntry, stat); },
                }))
              : []),
            ...(sheetEntry.item.type === 'consumable' && !sheetEntry.item.effects?.permanent_stat
              ? [{ title: 'Использовать', mode: 'default' as const, autoCloseDisabled: true, action: () => { void consumeInventoryItem(sheetEntry); } }]
              : []),
            ...(sheetIsEquipable
              ? [{ title: 'Надеть', mode: 'default' as const, autoCloseDisabled: true, action: () => { setItemSheet(null); void equipFromSheet(sheetEntry.item); } }]
              : []),
            ...(sheetEntry.item.type === 'book'
              ? [{ title: 'Вставить в слот техники', mode: 'default' as const, autoCloseDisabled: true, action: () => { void equipBook(sheetEntry.item); } }]
              : []),
            { title: 'Выбросить', mode: 'destructive' as const, autoCloseDisabled: true, action: () => { void dropFromRing(sheetEntry); } },
            { title: 'Отмена', mode: 'cancel' as const, autoCloseDisabled: true, action: () => { setItemSheet(null); } },
          ]}
          onClose={() => setItemSheet(null)}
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
              ? [{ title: 'Вынуть', mode: 'default' as const, autoCloseDisabled: true, action: () => { void removeSkillBook(skillSheet); } }]
              : inventory
                  .filter((i) => i.item.type === 'book' && bookSlotType(i.item) === skillSheet.slotType)
                  .map((i) => ({
                    title: i.item.name,
                    mode: 'default' as const,
                    autoCloseDisabled: true,
                    action: () => { void insertSkillBook(skillSheet, i.item.id); },
                  }))),
            { title: 'Отмена', mode: 'cancel' as const, autoCloseDisabled: true, action: () => { setSkillSheet(null); } },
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
          title={`${slotDef(equipSheet.slot)?.label ?? equipSheet.slot}${equipSheet.item ? `: ${equipSheet.item.name}` : ''}`}
          description={equipSheet.item ? (equipSheet.item.description || 'Нет описания') : 'Пустой слот'}
          actions={[
            ...(equipSheet.item
              ? [{ title: 'Снять', mode: 'default' as const, autoCloseDisabled: true, action: () => { setEquipSheet(null); void performUnequip(equipSheet.slot); } }]
              : inventory
                  .filter((i) => equipError(i.item, equipSheet.slot, items, playerLevel) === null)
                  .map((i) => ({
                    title: i.item.name,
                    mode: 'default' as const,
                    autoCloseDisabled: true,
                    action: () => { setEquipSheet(null); void performEquip(i.item, equipSheet.slot); },
                  }))),
            { title: 'Отмена', mode: 'cancel' as const, autoCloseDisabled: true, action: () => { setEquipSheet(null); } },
          ]}
          onClose={() => setEquipSheet(null)}
          onClosed={() => {}}
        />
      )}
    </>
  );
}
