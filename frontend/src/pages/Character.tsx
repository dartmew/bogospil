import { useEffect, useState } from 'react';
import { Avatar, Div, Group, Header, SimpleCell, Spinner } from '@vkontakte/vkui';
import { fetchPlayer, getVkUser } from '../api';
import type { Player, VkUser } from '../api';

export default function Character() {
  const [player, setPlayer] = useState<Player | null>(null);
  const [user, setUser] = useState<VkUser | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchPlayer().then(setPlayer).catch((e) => setError(e.message));
    getVkUser().then(setUser);
  }, []);

  if (error) return <Div>{error}</Div>;
  if (!player) return <Spinner size="l" style={{ margin: '40px auto' }} />;

  const name = user ? `${user.first_name} ${user.last_name}` : 'Восходящий';

  return (
    <>
      <Group>
        <Div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <Avatar size={72} src={user?.photo_100}>{name.charAt(0)}</Avatar>
          <div>
            <div style={{ fontSize: 18, fontWeight: 600 }}>{name}</div>
            <div style={{ color: 'var(--vkui--color_text_secondary)' }}>
              Уровень {player.max_floor}
            </div>
          </div>
        </Div>
      </Group>

      <Group>
        <Div>
          <div style={{ background: 'var(--vkui--color_background_secondary)', borderRadius: 12, padding: 12 }}>
            {/* Валюты */}
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 12 }}>
              <div style={{ textAlign: 'center', flex: 1 }}>
                <div>🪙 {player.gold}</div>
                <div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Золото</div>
              </div>
              <div style={{ textAlign: 'center', flex: 1 }}>
                <div>⭐ {player.reputation}</div>
                <div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Репутация</div>
              </div>
              <div style={{ textAlign: 'center', flex: 1 }}>
                <div>💀 {player.trophies}</div>
                <div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Трофеи</div>
              </div>
            </div>

            {/* Разделитель */}
            <div style={{ height: 1, background: 'var(--vkui--color_separator_primary)', marginBottom: 12 }} />

            {/* Статы */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 12 }}>
              <div style={{ textAlign: 'center' }}><div>💪 {player.strength}</div><div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Сила</div></div>
              <div style={{ textAlign: 'center' }}><div>🏃 {player.agility}</div><div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Ловкость</div></div>
              <div style={{ textAlign: 'center' }}><div>❤️ {player.endurance}</div><div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Выносливость</div></div>
              <div style={{ textAlign: 'center' }}><div>🍀 {player.luck}</div><div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Удача</div></div>
              <div style={{ textAlign: 'center' }}><div>🎯 {player.accuracy}</div><div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Точность</div></div>
              <div style={{ textAlign: 'center' }}><div>🧠 {player.concentration}</div><div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Концентрация</div></div>
              <div style={{ textAlign: 'center' }}><div>⚔️ {player.attack}</div><div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Атака</div></div>
              <div style={{ textAlign: 'center' }}><div>🗡️ {player.penetration}</div><div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Пробивание</div></div>
              <div style={{ textAlign: 'center' }}><div>🛡️ {player.armor}</div><div style={{ color: 'var(--vkui--color_text_secondary)', fontSize: 13 }}>Броня</div></div>
            </div>
          </div>
        </Div>
      </Group>
    </>
  );
}