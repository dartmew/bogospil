import './index.css';
import '@vkontakte/vkui/dist/vkui.css';
import '@vkontakte/vkui/dist/components.css';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.tsx';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);