import secrets

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import settings
from app.infrastructure.events import GLOBAL_CHANNEL
from app.infrastructure.redis import redis_client

router = APIRouter()


@router.websocket('/ws')
async def ws_events(websocket: WebSocket):
    '''Живой поток событий: подписывается на game:events и стримит клиенту.

    Авторизация — query-параметр ?token=<MODERATOR_TOKEN> (браузер не умеет
    слать кастомные заголовки в WebSocket, поэтому токен в URL).
    '''
    token = websocket.query_params.get('token', '')
    if not settings.moderator_token or not secrets.compare_digest(token, settings.moderator_token):
        await websocket.close(code=4401)
        return

    await websocket.accept()

    pubsub = redis_client.pubsub()
    await pubsub.subscribe(GLOBAL_CHANNEL)
    try:
        while True:
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if msg and msg['type'] == 'message':
                await websocket.send_text(msg['data'])
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await pubsub.aclose()
        except Exception:
            pass
