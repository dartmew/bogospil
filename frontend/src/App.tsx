import { useState } from 'react';
import {
  AdaptivityProvider, AppRoot, ConfigProvider, Panel, PanelHeader,
  SplitCol, SplitLayout, Tabbar, TabbarItem, View,
} from '@vkontakte/vkui';
import Character from './pages/Character';
import Inventory from './pages/Inventory';

const PANELS = { character: 'character', inventory: 'inventory', skills: 'skills' };

export default function App() {
  const [activePanel, setActivePanel] = useState(PANELS.character);

  return (
    <ConfigProvider>
      <AdaptivityProvider>
        <AppRoot>
          <SplitLayout>
            <SplitCol>
              <View activePanel='main'>
                <Panel id='main'>
                  <PanelHeader>Профиль</PanelHeader>
                  <Character />
                  <Inventory />
                </Panel>
              </View>
            </SplitCol>
          </SplitLayout>
        </AppRoot>
      </AdaptivityProvider>
    </ConfigProvider>
  );
}