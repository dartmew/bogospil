# Деплой VK Mini App

Чек-лист для выкладывания Mini App на публичный HTTPS-домен и запуска в VK.

## Схема

После сборки фронтенд — это статические файлы `frontend/dist`. Браузер открывает их по
адресу `https://game.example.ru/`. Эти же страницы делают запросы к относительным путям
`/players/...` (так устроен `frontend/src/api.ts`).

В dev-режиме запросы `/players` перехватывает Vite и перенаправляет на FastAPI :8000.
На сервере Vite нет, поэтому ту же роль выполняет Caddy (или nginx):

```text
Браузер → https://game.example.ru/            → статика frontend/dist
Браузер → https://game.example.ru/players/... → Caddy → FastAPI 127.0.0.1:8000
```

Это называется **обратным проксированием**. Оно сохраняет путь и query-параметры
(`vk_user_id`, `sign` и остальные) при передаче в FastAPI. Фронтенд и API находятся на
одном источнике, поэтому CORS не нужен.

## Где взять домен

Домен — это имя сайта, а не отдельная программа. Варианты:

1. **Поддомен уже имеющегося домена** — самый простой вариант. Например, если есть
   `example.ru`, можно создать `game.example.ru` в DNS-панели и поставить A-запись на
   публичный IPv4 сервера Timeweb. Покупать новый домен не нужно.
2. **Купить домен** в Timeweb или у другого регистратора. Подойдёт `.ru`, `.com` или
   другая зона. Ориентир по стоимости — сотни рублей в год, точная цена зависит от зоны
   и акций регистратора. После покупки добавить A-запись на IP VPS.
3. **Временный адрес для теста** — DuckDNS, nip.io или sslip.io. Он бесплатный и годится
   для черновика, но для VK-приложения лучше собственный домен с постоянным адресом.

Публичный IPv4 VPS смотри в панели Timeweb (обычно в карточке сервера / сети). Если у VPS
есть IPv6 и домен хочет его использовать, нужна отдельная AAAA-запись.

Сертификат HTTPS отдельно покупать не обязательно: Caddy автоматически получит
бесплатный сертификат Let's Encrypt, если домен уже указывает на VPS и открыты порты 80/443.

## Что нужно на VPS

- Node.js и npm для сборки фронтенда (или собери `npm run build` локально и загрузи `dist`).
- Python/venv для backend.
- PostgreSQL и Redis из `docker compose`.
- Caddy или nginx как reverse proxy и раздатчик статики.

Укажи в VPS firewall входящие 80 и 443. Порт 8000 не нужно открывать наружу: FastAPI
должен слушать только `127.0.0.1:8000`, а внешние запросы к `/players` будет принимать Caddy.
Порты PostgreSQL (5433) и Redis (6379) тоже не открывай в интернет.

## Пример Caddyfile

Установи Caddy (инструкция для твоей ОС — на caddyserver.com/docs/install), затем создай
`/etc/caddy/Caddyfile` примерно такого вида:

```caddyfile
game.example.ru {
    encode zstd gzip

    handle /players* {
        reverse_proxy 127.0.0.1:8000
    }

    handle {
        root * /opt/bogospil/frontend/dist
        try_files {path} /index.html
        file_server
    }
}
```

Замени `game.example.ru` на свой домен, а путь к `dist` — на фактический путь на VPS.
После изменения:

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Caddy сам выпустит сертификат и будет перенаправлять HTTP на HTTPS.

## Backend и переменные окружения

На VPS в `.env` должны быть заданы боевые значения:

```dotenv
VK_TOKEN=...
VK_CLIENT_SECRET=...
MODERATOR_TOKEN=...
POSTGRES_PASSWORD=...
```

`VK_CLIENT_SECRET` — это секрет Mini App из настроек VK-приложения. Если он пустой,
backend работает в dev-режиме и доверяет любому `vk_user_id` из URL. В продакшене
оставлять его пустым нельзя.

Backend поднимается, например, через systemd:

```bash
cd /opt/bogospil/backend
source .venv/bin/activate
alembic upgrade head
python -m app.seed
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Seed нужен при выкатке новых книг/навыков. Для обычного обновления кода без новых данных
его можно не запускать; миграции нужны только при наличии новых файлов Alembic.

## Проверка перед регистрацией в VK

1. `https://game.example.ru/` открывает Mini App в обычном браузере.
2. Без `VK_CLIENT_SECRET` сервер не считается готовым к VK-запуску.
3. С заданным `VK_CLIENT_SECRET` запрос
   `https://game.example.ru/players?vk_user_id=123` без подписи должен вернуть **401
   Invalid sign**. Это подтверждает, что dev-режим закрыт.
4. В VK-кабинете приложения укажи публичный HTTPS-адрес.
5. Запусти приложение на своём VK-аккаунте: фронтенд сам вызовет `VKWebAppInit` и
   передаст query-параметры запуска VK в запросы `/players`.

## Безопасность

- Не публикуй панель модератора на этом же домене без отдельной авторизации.
  Она слушает свой порт 8001 и должна оставаться на localhost / за VPN.
- Не коммить `.env` с `VK_TOKEN`, `VK_CLIENT_SECRET`, `MODERATOR_TOKEN` и паролями.
- Не публикуй dev-режим с пустым `VK_CLIENT_SECRET`: подмена `?vk_user_id=...` позволит
  действовать от имени другого игрока.
