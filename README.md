# Башня Сокровенных Небес: Восхождение

<img width="1920" height="768" alt="bogospil-cover-final" src="https://github.com/user-attachments/assets/283e57e0-ad43-40f1-b4a8-d5070fc6b6be" />


Текстовая MMORPG во ВКонтакте. Игрок — **Восходящий**, который поднимается по бесконечной Башне Сокровенных Небес:
исследует этажи, сражается с монстрами и Хранителями, собирает лут и прокачивает персонажа.

Геймплей живёт в **чате с VK-ботом**, а персонаж (статы, инвентарь, экипировка, навыки, магазин) —
в **VK Mini App**. Это учебный проект по дисциплине «Разработка клиент-серверных приложений»:
акцент на **клиент-серверном срезе** — два клиента, один сервер, REST API и база данных.

---

## Содержание

- [Возможности](#возможности)
- [Архитектура](#архитектура)
- [Технологический стек](#технологический-стек)
- [Структура проекта](#структура-проекта)
- [Быстрый старт](#быстрый-старт)
- [Переменные окружения](#переменные-окружения)
- [Тестирование](#тестирование)
- [REST API](#rest-api)
- [Документация](#документация)
- [Дорожная карта](#дорожная-карта)

---

## Возможности

- **Два клиента — один сервер**: VK-бот (игровой цикл) + VK Mini App (персонаж/инвентарь) поверх единого ядра.
- **Игровой цикл**: Город → Башня → «Исследовать» → событие → бой → Хранитель → «Выше».
- **Пошаговый бой**: атака, активные навыки (кулдауны), зелья (одно за ход), побег, криты, броня/пробивание.
- **Хранители этажей** с «подкидкой» (10% базовая вероятность, гарантия после 15 исследований).
- **События «Исследовать»**: Засада демонических зверей, Нефритовый сундук (в 20% случаев это мимик), Вор-зверёк, Лабиринт тумана, Камень Дао, Пустой зал.
- **Картинки в VK-боте**: арты локаций, событий, врагов и 12 случайных фонов Башни приходят вложениями VK (`photo…`); 42 финальных арта загружены и описаны в `art_manifest.json`, загрузчик — `upload_vk_art.py`.
- **Смерть и травмы**: воскрешение через 5 минут, травма (−5% max HP), 25% шанс потери статы.
- **Экономика**: золото / репутация / трофеи; таверна, гильдия, часовня, магазин.
- **Экипировка + навыки**: оружие/броня/украшения; 3 активных + 6 пассивных книг навыков.
- **Расходники и материалы**: зелье лечения (50% HP), улучшенное зелье лечения (100% HP), антидот (пока без эффекта), Небесное ядро (+1 навсегда к выбранной характеристике), Ядро зверя, мясо, травы, многолетнее семечко, лунная роса; Алхимическая печь (50 Ядер зверя → 30% шанс Небесного ядра).
- **REST API + Swagger**, авторизация через подпись VK Mini App (HMAC-SHA256).
- **Событийный слой**: игровые события (бой, движение, экономика) публикуются в Redis Pub/Sub.
- **Панель модератора**: метрики, поиск игроков, спектейт, сброс/выдача, аудит — с живой лентой по WebSocket.
- **86 тестов**: юнит, интеграционные (БД/Redis), REST API (ошибки + конкурентность) + нагрузка (Locust).

---

## Архитектура

Слоистая (hexagonal) — ядро отделено от адаптеров, поэтому оба клиента взаимозаменяемы:

```mermaid
flowchart LR
    U["👤 Игрок"] -->|"кнопки / текст"| Bot["VK-бот (vkbottle, Long Poll)"]
    U -->|"веб / REST"| MA["VK Mini App (React + VKUI)"]
    Bot -->|"игровые команды"| S["Сервер (FastAPI + ядро)"]
    MA -->|"HTTP/REST"| S
    S --> PG[("PostgreSQL 18")]
    S --> RD[("Redis 7")]
```

Подробные C4-диаграммы (контекст → контейнеры → компоненты) и ER-модель данных — в [`docs/02-Архитектура.md`](docs/02-Архитектура.md).

| Слой | Ответственность |
|---|---|
| `adapters/` | клиенты: бот (`vkbot`), REST (`rest`), панель модератора (`moderation`) |
| `application/` | сервисы-сценарии (combat, economy, inventory, players, progression) |
| `domain/` | чистые правила без I/O (combat, engine, events, game, monster) |
| `infrastructure/` | ORM-модели, репозитории, PostgreSQL/Redis |

События игровых действий публикуются в Redis Pub/Sub (`game:events`); панель модератора стримит их по WebSocket.

---

## Технологический стек

| Слой | Технологии |
|---|---|
| Backend | Python 3.14, FastAPI, SQLAlchemy 2 (async), asyncpg, Alembic, Pydantic v2 |
| Бот | vkbottle (Bots Long Poll) |
| Frontend | React 19, VKUI 8, Vite 8, TypeScript |
| Базы данных | PostgreSQL 18 (состояние), Redis 7 (сессии/таймеры/кулдауны) |
| Инфраструктура | Docker Compose |

---

## Структура проекта

```
bogospil/
├── backend/
│   ├── alembic/               # миграции БД
│   ├── app/
│   │   ├── adapters/          # vkbot (бот), rest (FastAPI), moderation (панель модератора)
│   │   ├── application/       # сервисы: combat, combat_stats, economy, inventory, players, progression
│   │   ├── domain/            # чистые правила: combat, engine, events, game, monster
│   │   ├── infrastructure/    # models, repositories, db, redis, events (Pub/Sub)
│   │   ├── config.py          # настройки (pydantic-settings)
│   │   ├── main.py            # FastAPI entrypoint
│   │   └── seed.py            # наполнение БД (предметы/навыки/архетипы)
│   ├── tests/                 # 43 юнит + 6 интеграционных + 20 REST API
│   ├── locustfile.py          # нагрузочный тест (Locust)
│   ├── requirements.txt
│   └── alembic.ini
├── frontend/                  # React + VKUI + Vite (Mini App)
│   ├── src/
│   └── package.json
├── docs/                      # ТЗ, архитектура, презентация
│   └── game_design/           # концепция, баланс, план работ
├── docker-compose.yml         # PostgreSQL 18 + Redis 7
├── .env.example
└── README.md
```

---

## Быстрый старт

### Требования

- Python 3.14+
- Node.js 20+ и npm (или pnpm)
- Docker и Docker Compose

### 1. Переменные окружения

```bash
cp .env.example .env
```

Открой `.env` и заполни:

- `VK_TOKEN` — токен сообщества ВКонтакте (для бота).
- `VK_CLIENT_SECRET` — секрет VK Mini App. Оставь **пустым** для локальной разработки (отключает проверку подписи).

### 2. Базы данных

```bash
docker compose up -d
```

### 3. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
```

### 4. Запуск сервисов (четыре процесса)

```bash
# Бот (геймплей во ВКонтакте)
cd backend
python -m app.adapters.vkbot.main

# REST API (для Mini App)
cd backend
uvicorn app.main:app --reload --port 8000

# Панель модератора (отдельный порт, localhost)
cd backend
uvicorn app.adapters.moderation.app:app --port 8001 --host 127.0.0.1

# Frontend (Mini App)
cd frontend
npm install
npm run dev          # http://localhost:5173
```

Swagger: <http://localhost:8000/docs>. Панель модератора: <http://localhost:8001/>.

---

## Переменные окружения

Все настройки читаются из `.env` в корне репозитория.

| Переменная | По умолчанию | Описание |
|---|---|---|
| `POSTGRES_USER` | `bogospil` | пользователь БД |
| `POSTGRES_PASSWORD` | — | пароль БД (обязателен) |
| `POSTGRES_DB` | `bogospil` | имя БД |
| `POSTGRES_HOST` | `localhost` | хост БД |
| `POSTGRES_PORT` | `5433` | порт БД (docker пробрасывает 5433→5432) |
| `REDIS_URL` | `redis://localhost:6379` | Redis |
| `VK_TOKEN` | — | токен сообщества для бота |
| `VK_CLIENT_SECRET` | — | секрет Mini App; пусто = dev-режим (без проверки подписи) |
| `MODERATOR_TOKEN` | — | токен доступа к панели модератора |

---

## Тестирование

```bash
cd backend
pytest
```

Ожидается **86 passed** (юнит, интеграционные с БД/Redis и REST API: типовые, граничные, ошибки и конкурентность). Интеграционные тесты требуют поднятого
Docker (`docker compose up -d`) и загруженного сида (`python -m app.seed`); при недоступности
PostgreSQL/Redis они пропускаются с понятным сообщением.

### Нагрузочные и стресс-тесты (Locust)

```bash
cd backend
# игровой сервер должен быть поднят на :8000

# Нагрузочный тест: 50 клиентов
python -m locust -f locustfile.py --headless -u 50 -r 5 -t 30s --host http://localhost:8000

# С HTML-отчётом (для защиты)
python -m locust -f locustfile.py --headless -u 50 -r 5 -t 30s --host http://localhost:8000 --html locust-report.html
```

**Результаты** (один сервер, PostgreSQL 18 + Redis 7):

| Сценарий | Запросов | Отказов | RPS | median | p95 | p99 |
|---|---|---|---|---|---|---|
| Нагрузочный (50 клиентов) | 6067 | 0 | ~204 | 9 ms | 43 ms | 94 ms |
| Стресс (66 000 клиентов) | — | 0 | — | — | — | 500+ с |

Вывод: сервер держит ~200 RPS при 50 клиентах; под экстремальной нагрузкой (66 000 клиентов) **не падает**, а деградирует в очередь. Узкое место — пул соединений PostgreSQL (15), лечится увеличением `pool_size` или репликой на чтение.

---

## REST API

Ключевые эндпоинты (префикс `/players`, авторизация — `vk_user_id` + подпись `sign`):

| Метод | Путь | Описание |
|---|---|---|
| GET | `/health` | проверка живости |
| GET | `/players` | профиль + боевые статы |
| GET | `/players/inventory` | инвентарь + экипировка |
| GET | `/players/skills` | слоты навыков |
| GET | `/players/skills/catalog` | каталог навыков |
| GET | `/players/shop/catalog` | каталог магазина |
| POST | `/players/equipment/{slot}` | надеть/снять экипировку |
| POST | `/players/skills/{type}/{index}/insert/{item_id}` | вставить книгу |
| POST | `/players/skills/{type}/{index}/remove` | вынуть книгу |
| POST | `/players/inventory/{item_id}/use` | использовать предмет |
| POST | `/players/inventory/{item_id}/sell` | продать |
| POST | `/players/inventory/{item_id}/drop` | выбросить |
| POST | `/players/shop/buy/{item_id}` | купить |

Полная спецификация — в [`docs/01-Техническое-задание.md`](docs/01-Техническое-задание.md) и в Swagger `/docs`.

---

## Документация

| Файл | Что это |
|---|---|
| [`docs/01-Техническое-задание.md`](docs/01-Техническое-задание.md) | ТЗ: требования, модель данных, use-cases, API |
| [`docs/02-Архитектура.md`](docs/02-Архитектура.md) | C4-диаграммы, ER-модель данных и слои |
| [`docs/03-Презентация.pptx`](docs/03-Презентация.pptx) | слайды к защите |
| [`docs/game_design/01-Концепция.md`](docs/game_design/01-Концепция.md) | геймдизайн (GDD) |
| [`docs/game_design/02-Баланс-и-формулы.md`](docs/game_design/02-Баланс-и-формулы.md) | формулы и баланс |
| [`docs/game_design/03-План-работы.md`](docs/game_design/03-План-работы.md) | план и прогресс по фазам |

---

## Дорожная карта (post-MVP)

- **PvP / Арена** (реальное время) и рейтинг.
- **Классы**, биомы, рюкзак, сон в таверне.
- Деплой на VPS, глобальный чат и аукцион.

---

## Лицензия

Учебный проект. Код — для демонстрации и защиты в рамках дисциплины.
