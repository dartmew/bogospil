import { useEffect, useState } from 'react';
import { Div, Group, Header, SimpleCell, Spinner } from '@vkontakte/vkui';
import { fetchPlayer } from '../api';
import type { Player } from '../api';

export default function Character() {
  const [player, setPlayer] = useState<Player | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchPlayer().then(setPlayer).catch((e) => setError(e.message));
  }, []);

  if (error) return <Div>{error}</Div>;
  if (!player) return <Spinner size="l" style={{ margin: '40px auto' }} />;

  return (
    <>
      <Group>
        <SimpleCell>📍 Этаж {player.current_floor} (макс. {player.max_floor})</SimpleCell>
        <SimpleCell>❤️ HP {player.hp}/{player.max_hp}</SimpleCell>
        <SimpleCell>🍖 Сытость {player.satiety}%</SimpleCell>
        <SimpleCell>🪙 {player.gold} · ⭐ {player.reputation} · 💀 {player.trophies}</SimpleCell>
      </Group>
      <Group header={<Header>Статы</Header>}>
        <SimpleCell>Сила: {player.strength}</SimpleCell>
        <SimpleCell>Ловкость: {player.agility}</SimpleCell>
        <SimpleCell>Выносливость: {player.endurance}</SimpleCell>
        <SimpleCell>Удача: {player.luck}</SimpleCell>
        <SimpleCell>Точность: {player.accuracy}</SimpleCell>
        <SimpleCell>Концентрация: {player.concentration}</SimpleCell>
        <SimpleCell>Травм: {player.trauma_count}</SimpleCell>
      </Group>
    </>
  );
}