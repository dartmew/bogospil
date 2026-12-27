import { useEffect, useState } from 'react';
import { Avatar, Spinner } from '@vkontakte/vkui';
import { getVkUser } from '../api';
import type { Player, VkUser } from '../api';

const CHARACTER_STATS = [
  { icon: '💪', key: 'strength', label: 'Сила' },
  { icon: '🏃', key: 'agility', label: 'Ловкость' },
  { icon: '❤️', key: 'endurance', label: 'Выносливость' },
  { icon: '🍀', key: 'luck', label: 'Удача' },
  { icon: '🎯', key: 'accuracy', label: 'Точность' },
  { icon: '🧠', key: 'concentration', label: 'Концентрация' },
  { icon: '⚔️', key: 'attack', label: 'Атака' },
  { icon: '🗡️', key: 'penetration', label: 'Пробивание' },
  { icon: '🛡️', key: 'armor', label: 'Броня' },
] as const;

export default function Character({ player }: { player: Player | null }) {
  const [user, setUser] = useState<VkUser | null>(null);

  useEffect(() => {
    getVkUser().then(setUser);
  }, []);

  if (!player) return <Spinner size="l" style={{ margin: '40px auto' }} />;

  const name = user ? `${user.first_name} ${user.last_name}` : 'Восходящий';

  return (
    <section className="character-summary" aria-label="Сводка персонажа">
      <div className="character-summary__profile">
        <Avatar size={68} src={user?.photo_100} className="character-summary__avatar">{name.charAt(0)}</Avatar>
        <div className="character-summary__identity">
          <div className="character-summary__eyebrow">Путь восхождения</div>
          <div className="character-summary__name">{name}</div>
          <div className="character-summary__floor">Ступень {player.max_floor}<span aria-hidden="true"> · </span>восхождение</div>
        </div>
        <div className="character-summary__wallet" aria-label="Доходы и награды">
          <div className="currency-chip">
            <span className="currency-chip__icon" aria-hidden="true">🪙</span>
            <strong>{player.gold}</strong>
            <small>Золото</small>
          </div>
          <div className="currency-chip">
            <span className="currency-chip__icon" aria-hidden="true">⭐</span>
            <strong>{player.reputation}</strong>
            <small>Репутация</small>
          </div>
          <div className="currency-chip">
            <span className="currency-chip__icon" aria-hidden="true">💀</span>
            <strong>{player.trophies}</strong>
            <small>Трофеи</small>
          </div>
        </div>
      </div>

      <div className="character-summary__rule" />

      <div className="character-stats" role="list" aria-label="Характеристики">
        {CHARACTER_STATS.map((stat) => (
          <div className="character-stat" role="listitem" key={stat.key}>
            <span className="character-stat__icon" aria-hidden="true">{stat.icon}</span>
            <span className="character-stat__label">{stat.label}</span>
            <strong className="character-stat__value">{player[stat.key]}</strong>
          </div>
        ))}
      </div>
    </section>
  );
}
