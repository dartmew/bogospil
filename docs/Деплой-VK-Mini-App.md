# Деплой VK Mini App на Ubuntu VPS

Целевой сервер: Ubuntu с Docker Engine и доступом в интернет, например Timeweb VPS.
На сервере не нужны Node.js/Python/Caddy — всё собирается и запускается в Docker Compose.

## Схема

```text
Интернет / VK Mini App
        │  HTTPS :443, HTTP :80 (редирект на HTTPS)
        ▼
   caddy (Caddy, автоматический Let's Encrypt)
        │  reverse_proxy app:8000
        ▼
   app ─ FastAPI (/players, /health) + статика frontend/dist + VK-бот
        ├── postgres:5432 (внутренняя сеть Docker)
        └── redis:6379    (внутренняя сеть Docker)
```

Наружу открываются только 80 и 443. `app`, `postgres` и `redis` не публикуют порты на хост.
Caddy проксирует весь домен на `app:8000`; FastAPI сам отдаёт собранный React-файл на `/`
и API на `/players`. Поэтому фронтенд и API находятся на одном источнике, а CORS не нужен.

## 1. Домен и DNS

Нужен домен или поддомен, например `game.example.ru`. В DNS добавь **A-запись** на публичный
IPv4 VPS. Если есть IPv6 — при желании AAAA-запись.

Проверка с ноутбука:

```bash
nslookup game.example.ru
```

В ответе должен быть IP сервера. Сертификат HTTPS отдельно покупать не нужно: Caddy выпустит
бесплатный сертификат Let's Encrypt автоматически после первого запуска.

## 2. Установка Docker на Ubuntu

Официальная инструкция: <https://docs.docker.com/engine/install/ubuntu/>.
После установки Docker Engine и плагина Compose проверь:

```bash
docker --version
docker compose version
```

Пользователя можно добавить в группу `docker`, чтобы не писать `sudo` перед каждой командой:

```bash
sudo usermod -aG docker "$USER"
# перелогиниться по SSH после этого
```

## 3. Код на сервере

```bash
sudo mkdir -p /opt/bogospil
sudo chown "$USER":"$USER" /opt/bogospil
git clone <URL-репозитория> /opt/bogospil
cd /opt/bogospil
```

Если сервер уже используется — обнови код через `git pull` и переходи в `/opt/bogospil`.
Нужна ветка `main` с актуальными изменениями.

## 4. Файл `.env`

Создай `.env` из примера:

```bash
cd /opt/bogospil
cp .env.example .env
nano .env
```

Заполни:

```dotenv
DOMAIN=game.example.ru
POSTGRES_USER=bogospil
POSTGRES_PASSWORD=длинный_случайный_пароль_без_символа_dollar
POSTGRES_DB=bogospil
VK_TOKEN=токен_сообщества
VK_CLIENT_SECRET=защищённый_ключ_Mini_App_из_настроек_VK
MODERATOR_TOKEN=длинный_случайный_токен_панели_модератора
```

- `DOMAIN` — ровно тот домен, A-запись которого указывает на VPS.
- `VK_CLIENT_SECRET` должен быть **не пустым**. С пустым секретом backend работает в dev-режиме
  и доверяет любому `vk_user_id` из URL.
- `VK_TOKEN` нужен для работы VK-бота.
- Не коммить `.env` и не пересылай его в чат.

`POSTGRES_HOST`, `POSTGRES_PORT` и `REDIS_URL` для контейнеров задаёт `docker-compose.prod.yml`;
локальный `.env` для разработки менять не нужно.

## 5. Запуск одной командой

```bash
cd /opt/bogospil
docker compose -f docker-compose.prod.yml up -d --build
```

Что произойдёт:

1. Docker соберёт фронтенд (`npm ci && npm run build`) в первом stage.
2. Соберёт Python-образ с FastAPI, VK-ботом, Alembic и `seed`.
3. Поднимет PostgreSQL и Redis и дождётся их healthcheck.
4. `app` выполнит `alembic upgrade head`, затем идемпотентный `python -m app.seed`.
5. `app` запустит FastAPI на внутреннем :8000 и VK-бота.
6. Caddy дождётся healthcheck приложения, получит HTTPS-сертификат и начнёт проксировать трафик.

Первая сборка может занять несколько минут (скачивание образов и pip/npm-пакетов).

Проверка:

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f app
```

В логах должны быть миграции, `Seed завершён`, запуск Uvicorn и запуск VK-бота.
В `ps` сервисы должны быть `Up`/`healthy`; `app`, `postgres` и `redis` — без опубликованных
портов наружу, `caddy` — с `0.0.0.0:80` и `0.0.0.0:443`.

## 6. Фаервол Timeweb / Ubuntu

В панели VPS и/или в UFW разреши входящие **22/tcp** (SSH), **80/tcp**, **443/tcp**.
Не открывай 8000, 5432, 5433, 6379, 8001 наружу.

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status
```

## 7. Проверка приложения

С ноутбука:

```bash
curl -I https://game.example.ru/
curl https://game.example.ru/health
```

Корень должен вернуть HTML Mini App (`200 OK`), `/health` — `{"status":"ok"}`.

Проверка, что подпись VK включена (dev-режим закрыт):

```bash
curl -i "https://game.example.ru/players?vk_user_id=123456"
```

Ожидается **401 Invalid sign**. Если вместо этого пришёл ответ с данными игрока или 401
«Missing vk_user_id», значит `VK_CLIENT_SECRET` пустой/неверный — исправь `.env` и выполни
`docker compose -f docker-compose.prod.yml up -d`.

Важно: с включённым секретом локальная ссылка `?vk_user_id=...` без подписи VK больше не
подходит для входа в продовый Mini App — это ожидаемо. Для локальной разработки используй
dev-режим на ноутбуке с пустым `VK_CLIENT_SECRET`.

## 8. Регистрация Mini App в VK

1. Создай Mini App в кабинете сообщества VK и привяжи его к сообществу.
2. В настройках приложения укажи публичный HTTPS-адрес: `https://game.example.ru/`.
3. Скопируй защищённый ключ приложения в `VK_CLIENT_SECRET` на сервере.
4. Добавь себя в тестировщики/администраторы.
5. Запусти приложение по ссылке `https://vk.com/app<APP_ID>`.

Фронтенд сам вызывает `VKWebAppInit` при старте и передаёт query-параметры запуска VK
(`vk_user_id`, `sign`, ...) в запросы `/players`. Без корректного `VK_CLIENT_SECRET` на сервере
подписанные запросы будут отклоняться.

## Обновление после изменений кода

```bash
cd /opt/bogospil
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

При старте обновлённый контейнер сам выполнит миграции и seed. Данные PostgreSQL и сертификаты
Caddy хранятся в именованных Docker volumes и пересборкой не затираются.

## Резервная копия БД

Перед обновлениями можно делать дамп:

```bash
cd /opt/bogospil
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U bogospil bogospil > backup-$(date +%F).sql
```

## Безопасность

- Панель модератора (`app.adapters.moderation.app:app`, порт 8001) в этот Compose не входит.
  Не публикуй её на том же домене без отдельной защиты; при необходимости запускай только на
  localhost и ходи через SSH-туннель.
- Не публикуй dev-режим с пустым `VK_CLIENT_SECRET`.
- Не коммить `.env` с токенами и паролями.
