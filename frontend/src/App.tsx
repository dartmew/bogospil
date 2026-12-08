import { useEffect, useState } from 'react';
import { AdaptivityProvider, AppRoot, ConfigProvider, Epic, Panel, PanelHeader, SplitCol, SplitLayout, Tabbar, TabbarItem, View } from '@vkontakte/vkui';
import Character from './pages/Character';
import Inventory from './pages/Inventory';
import Shop from './pages/Shop';
import { fetchPlayer } from './api';
import type { Player } from './api';

export default function App() {
  const [player, setPlayer] = useState<Player | null>(null);
  const [activeStory, setActiveStory] = useState('character');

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
              <Epic
                activeStory={activeStory}
                tabbar={
                  <Tabbar>
                    <TabbarItem aria-label="Персонаж" selected={activeStory === 'character'} onClick={() => setActiveStory('character')}>
                      Персонаж
                    </TabbarItem>
                      <TabbarItem aria-label="Лавка" selected={activeStory === 'shop'} onClick={() => setActiveStory('shop')}>
                        Лавка
                      </TabbarItem>
                  </Tabbar>
                }
              >
                <View id="character" activePanel="character-panel">
                  <Panel id="character-panel">
                    <PanelHeader>Персонаж</PanelHeader>
                    <Character player={player} />
                    <Inventory onChanged={refreshPlayer} />
                  </Panel>
                </View>
                <View id="shop" activePanel="shop-panel">
                  <Panel id="shop-panel">
                    <PanelHeader>Лавка</PanelHeader>
                    <Shop gold={player?.gold ?? 0} onChanged={refreshPlayer} />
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