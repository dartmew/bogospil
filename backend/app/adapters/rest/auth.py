import base64
import hashlib
import hmac
from urllib.parse import parse_qsl

from fastapi import HTTPException, Request

from app.config import settings


def _verify_sign(raw_query: str, secret: str) -> bool:
    '''Проверка подписи VK Mini App по сырой строке запроса.'''
    sign = None
    pairs = []
    for part in raw_query.split('&'):
        if part.startswith('sign='):
            sign = part[len('sign='):]
        elif part:
            pairs.append(part)
    if sign is None:
        return False
    pairs.sort()
    data = '&'.join(pairs)
    digest = hmac.new(secret.encode(), data.encode(), hashlib.sha256).digest()
    expected = base64.urlsafe_b64encode(digest).decode().rstrip('=')
    return hmac.compare_digest(sign, expected)


async def get_vk_user(request: Request) -> int:
    '''Зависимость: проверяет подпись VK и возвращает vk_user_id.
    В dev-режиме (нет VK_CLIENT_SECRET) подпись не проверяется.'''
    raw_query = request.url.query
    if settings.vk_client_secret:
        if not _verify_sign(raw_query, settings.vk_client_secret):
            raise HTTPException(status_code=401, detail='Invalid sign')
    params = dict(parse_qsl(raw_query))
    vk_user_id = params.get('vk_user_id')
    if vk_user_id is None:
        raise HTTPException(status_code=401, detail='Missing vk_user_id')
    return int(vk_user_id)