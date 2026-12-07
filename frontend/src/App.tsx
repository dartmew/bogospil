import { useState } from 'react';
import {
  AdaptivityProvider, AppRoot, ConfigProvider, Panel, PanelHeader,
  SplitCol, SplitLayout, Tabbar, TabbarItem, View,
} from '@vkontakte/vkui';
import Character from './pages/Character';

const PANELS = { character: 'character', inventory: 'inventory', skills: 'skills' };

export default function App() {
  const [activePanel, setActivePanel] = useState(PANELS.character);

  return (
    <ConfigProvider>
      <AdaptivityProvider>
        <AppRoot>
          <SplitLayout>
            <SplitCol>
              <View activePanel={activePanel}>
                <Panel id={PANELS.character}>
                  <PanelHeader>Персонаж</PanelHeader>
                  <Character />
                </Panel>
                <Panel id={PANELS.inventory}>
                  <PanelHeader>Инвентарь</PanelHeader>
                  <div style={{ padding: 16 }}>Скоро</div>
                </Panel>
                <Panel id={PANELS.skills}>
                  <PanelHeader>Навыки</PanelHeader>
                  <div style={{ padding: 16 }}>Скоро</div>
                </Panel>
              </View>
            </SplitCol>
            <Tabbar>
              <TabbarItem selected={activePanel === PANELS.character} onClick={() => setActivePanel(PANELS.character)}>
                Персонаж
              </TabbarItem>
              <TabbarItem selected={activePanel === PANELS.inventory} onClick={() => setActivePanel(PANELS.inventory)}>
                Инвентарь
              </TabbarItem>
              <TabbarItem selected={activePanel === PANELS.skills} onClick={() => setActivePanel(PANELS.skills)}>
                Навыки
              </TabbarItem>
            </Tabbar>
          </SplitLayout>
        </AppRoot>
      </AdaptivityProvider>
    </ConfigProvider>
  );
}