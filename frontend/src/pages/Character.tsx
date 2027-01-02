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

function formatFoodRemaining(seconds: number): string {
  const total = Math.max(0, Math.ceil(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  const mm = String(minutes).padStart(2, '0');
  const ss = String(secs).padStart(2, '0');
  return hours > 0 ? `${hours}:${mm}:${ss}` : `${minutes}:${ss}`;
}

export default function Character({ player }: { player: Player | null }) {
  const [user, setUser] = useState<VkUser | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    getVkUser().then(setUser);
  }, []);

  const foodBuffExpiresAt = player?.food_buff?.expires_at ?? null;

  useEffect(() => {
    if (!foodBuffExpiresAt) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [foodBuffExpiresAt]);

  if (!player) return <Spinner size="l" style={{ margin: '40px auto' }} />;

  const name = user ? `${user.first_name} ${user.last_name}` : 'Восходящий';
  const buffEndsAt = player.food_buff ? Date.parse(player.food_buff.expires_at) : 0;
  const buffRemaining = Number.isFinite(buffEndsAt) ? Math.max(0, Math.ceil((buffEndsAt - now) / 1000)) : 0;
  const activeFood = player.food_buff && buffRemaining > 0 ? player.food_buff : null;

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
        {CHARACTER_STATS.map((stat) => {
          const foodBonus = activeFood?.stat === stat.key ? activeFood.bonus : 0;
          return (
            <div className="character-stat" role="listitem" key={stat.key}>
              <span className="character-stat__icon" aria-hidden="true">{stat.icon}</span>
              <span className="character-stat__label">
                {stat.label}
                {foodBonus > 0 && <span className="character-stat__bonus" title="Бонус от еды">+{foodBonus}</span>}
              </span>
              <strong className="character-stat__value">{player[stat.key] + foodBonus}</strong>
            </div>
          );
        })}
      </div>

      {activeFood && (
        <div className="character-food-buff" role="status">
          <span className="character-food-buff__icon" aria-hidden="true">🍲</span>
          <span className="character-food-buff__dish">{activeFood.name}</span>
          <span className="character-food-buff__effect">{activeFood.stat_label} +{activeFood.bonus}</span>
          <span className="character-food-buff__time">осталось {formatFoodRemaining(buffRemaining)}</span>
        </div>
      )}
    </section>
  );
}
