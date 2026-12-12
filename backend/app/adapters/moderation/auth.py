import secrets

from fastapi import HTTPException, Request

from app.config import settings


async def require_moderator(request: Request) -> None:
    '''Проверка токена модератора: заголовок Authorization: Bearer <MODERATOR_TOKEN>.'''
    if not settings.moderator_token:
        raise HTTPException(status_code=503, detail='MODERATOR_TOKEN is not configured')

    auth = request.headers.get('authorization', '')
    token = auth.removeprefix('Bearer ').strip()
    if not secrets.compare_digest(token, settings.moderator_token):
        raise HTTPException(status_code=401, detail='Invalid moderator token')
