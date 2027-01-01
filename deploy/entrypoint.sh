#!/bin/bash
set -euo pipefail

# При каждом старте контейнера приводим БД к актуальной схеме и синхронизируем контент
# (seed идемпотентен: обновляет существующие записи и добавляет новые).
python -m alembic upgrade head
python -m app.seed

uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers &
api_pid=$!

python -m app.adapters.vkbot.main &
bot_pid=$!

shutdown() {
    echo "Останавливаю API и VK-бота…"
    kill -TERM "$api_pid" "$bot_pid" 2>/dev/null || true
    wait "$api_pid" "$bot_pid" 2>/dev/null || true
}
trap shutdown TERM INT

# Если API или бот неожиданно упадут, контейнер завершится и Docker перезапустит его.
wait -n "$api_pid" "$bot_pid"
