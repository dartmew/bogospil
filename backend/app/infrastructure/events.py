import json
from datetime import datetime, timezone

from app.infrastructure.redis import redis_client

GLOBAL_CHANNEL = 'game:events'


async def publish_event(event_type: str, vk_id: int, data: dict | None = None) -> None:
    '''Опубликовать игровое событие в Redis Pub/Sub (канал game:events).

    Событие — «огонь и забыл»: не должно ронять основной флоу, поэтому все
    ошибки (например, Redis недоступен) глушатся.
    '''
    payload = {
        'type': event_type,
        'vk_id': vk_id,
        'data': data or {},
        'ts': datetime.now(timezone.utc).isoformat(),
    }
    try:
        await redis_client.publish(GLOBAL_CHANNEL, json.dumps(payload))
    except Exception:
        pass
