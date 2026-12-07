import { AdaptivityProvider, AppRoot, ConfigProvider, Panel, PanelHeader, SplitCol, SplitLayout, View } from '@vkontakte/vkui';
import Character from './pages/Character';
import Inventory from './pages/Inventory';

export default function App() {
  return (
    <ConfigProvider>
      <AdaptivityProvider>
        <AppRoot>
          <SplitLayout>
            <SplitCol>
              <View activePanel="main">
                <Panel id="main">
                  <PanelHeader>Персонаж</PanelHeader>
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