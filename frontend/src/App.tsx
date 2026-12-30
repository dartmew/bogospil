import { useEffect, useState } from 'react';
import { AdaptivityProvider, AppRoot, ConfigProvider, Epic, Panel, PanelHeader, SplitCol, SplitLayout, Tabbar, TabbarItem, View } from '@vkontakte/vkui';
import Character from './pages/Character';
import Inventory from './pages/Inventory';
import { fetchPlayer, initVkBridge } from './api';
import type { Player } from './api';

export default function App() {
  const [player, setPlayer] = useState<Player | null>(null);
  const refreshPlayer = async () => {
    try {
      setPlayer(await fetchPlayer());
    } catch {}
  };

  useEffect(() => {
    void initVkBridge();
    void refreshPlayer();
    const refreshWhenVisible = () => {
      if (document.visibilityState === 'visible') void refreshPlayer();
    };
    document.addEventListener('visibilitychange', refreshWhenVisible);
    return () => document.removeEventListener('visibilitychange', refreshWhenVisible);
  }, []);

  return (
    <ConfigProvider colorScheme="dark">
      <AdaptivityProvider>
        <AppRoot>
          <SplitLayout>
            <SplitCol>
              <Epic
                activeStory="character"
                tabbar={
                  <Tabbar>
                    <TabbarItem aria-label="Персонаж" selected>
                      Персонаж
                    </TabbarItem>
                  </Tabbar>
                }
              >
                <View id="character" activePanel="character-panel">
                  <Panel id="character-panel">
                    <PanelHeader>Персонаж</PanelHeader>
                    <main className="character-page">
                      <Character player={player} />
                      <Inventory onChanged={refreshPlayer} playerLevel={player?.max_floor ?? 0} />
                    </main>
                  </Panel>
                </View>
              </Epic>
            </SplitCol>
          </SplitLayout>
        </AppRoot>
      </AdaptivityProvider>
    </ConfigProvider>
  );
}
