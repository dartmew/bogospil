import { useEffect, useState } from 'react';
import { AdaptivityProvider, AppRoot, ConfigProvider, Panel, PanelHeader, SplitCol, SplitLayout, View } from '@vkontakte/vkui';
import Character from './pages/Character';
import Inventory from './pages/Inventory';
import { fetchPlayer } from './api';
import type { Player } from './api';

export default function App() {
  const [player, setPlayer] = useState<Player | null>(null);

  const refreshPlayer = async () => {
    try {
      setPlayer(await fetchPlayer());
    } catch {}
  };

  useEffect(() => {
    refreshPlayer();
  }, []);

  return (
    <ConfigProvider>
      <AdaptivityProvider>
        <AppRoot>
          <SplitLayout>
            <SplitCol>
              <View activePanel="main">
                <Panel id="main">
                  <PanelHeader>Персонаж</PanelHeader>
                  <Character player={player} />
                  <Inventory onChanged={refreshPlayer} />
                </Panel>
              </View>
            </SplitCol>
          </SplitLayout>
        </AppRoot>
      </AdaptivityProvider>
    </ConfigProvider>
  );
}