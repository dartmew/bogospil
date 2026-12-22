import { useEffect, useState } from 'react';
import { Button, Spinner } from '@vkontakte/vkui';
import { buyShopItem, fetchShopCatalog } from '../api';
import type { ShopItemOut } from '../api';
import { ItemIcon } from '../components/ItemIcon';

export default function Shop({ gold, onChanged }: { gold: number; onChanged: () => void }) {
  const [items, setItems] = useState<ShopItemOut[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);

  const load = async () => {
    setItems((await fetchShopCatalog()).items);
  };

  useEffect(() => {
    load().finally(() => setLoaded(true));
  }, []);

  const buy = async (item: ShopItemOut) => {
    try {
      await buyShopItem(item.item.id);
      setMessage({ text: `Куплено: ${item.item.name}`, ok: true });
      onChanged();
    } catch {
      setMessage({ text: 'Не хватает золота', ok: false });
    }
    setTimeout(() => setMessage(null), 2500);
  };

  if (!loaded) return <Spinner size="l" style={{ margin: '40px auto' }} />;

  return (
    <div style={{ padding: '0 16px' }}>
      <div style={{ color: 'var(--vkui--color_text_secondary)', marginBottom: 12 }}>🪙 {gold}</div>

      {items.map((it) => (
        <div key={it.item.id} style={{ background: 'var(--vkui--color_background_secondary)', borderRadius: 12, padding: 12, marginBottom: 8, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <ItemIcon item={it.item} size={40} />
              {it.item.name}
            </div>
            <div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>{it.item.description || 'Нет описания'}</div>
          </div>
          <Button size="s" onClick={() => buy(it)}>Купить {it.price} 🪙</Button>
        </div>
      ))}

      {message && (
        <div style={{
          position: 'fixed',
          bottom: 80,
          left: 16,
          right: 16,
          zIndex: 100,
          background: message.ok ? 'rgba(46,125,50,0.95)' : 'rgba(198,40,40,0.95)',
          color: '#fff',
          borderRadius: 8,
          padding: '10px 14px',
          boxShadow: '0 2px 8px rgba(0,0,0,0.2)',
        }}>
          {message.ok ? '✅' : '⚠️'} {message.text}
        </div>
      )}
    </div>
  );
}
