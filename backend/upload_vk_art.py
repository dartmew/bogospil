'''Загрузить финальные арты в VK и сохранить attachment ID в art_manifest.json.

Запуск (из backend):
    python upload_vk_art.py --art-root "C:\\path\\to\\bashnya-sokrovennyh-nebes"

Нужен VK_TOKEN сообщества с правом загружать фото. Уже загруженные картинки
пропускаются; для повторной загрузки одной или всех используй --force.
'''

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

from app.adapters.vkbot.art import ART_MANIFEST_PATH, load_art_manifest
from app.config import settings


VK_API = 'https://api.vk.com/method/'
VK_VERSION = '5.199'


def _vk_call(client: httpx.Client, method: str, params: dict) -> object:
    data = {'access_token': settings.vk_token, 'v': VK_VERSION, **params}
    for attempt in range(5):
        try:
            response = client.post(VK_API + method, data=data)
            payload = response.json()
        except (httpx.TimeoutException, httpx.NetworkError):
            if attempt == 4:
                raise
            time.sleep(1.5 * (attempt + 1))
            continue
        error = payload.get('error')
        if error is None:
            return payload['response']
        if error.get('error_code') == 6:  # Too many requests per second
            time.sleep(1.5 * (attempt + 1))
            continue
        raise RuntimeError(f"VK {method}: {error.get('error_code')} — {error.get('error_msg')}")
    raise RuntimeError(f'VK {method}: rate limit retries exhausted')


def upload_photo(client: httpx.Client, path: Path) -> str:
    '''Загрузить один PNG в сообщения сообщества и вернуть attachment.'''
    last_error = ''
    for attempt in range(5):
        try:
            upload_server = _vk_call(client, 'photos.getMessagesUploadServer', {})
            upload_response = client.post(
                upload_server['upload_url'],
                files={'photo': (path.name, path.read_bytes(), 'image/png')},
            )
            # VK upload-сервер периодически отвечает 5xx; это временно.
            if upload_response.status_code >= 500:
                raise RuntimeError(f"upload HTTP {upload_response.status_code}")
            upload_response.raise_for_status()
            uploaded = upload_response.json()
            if not uploaded.get('photo'):
                raise RuntimeError('upload response has no photo')
            saved = _vk_call(client, 'photos.saveMessagesPhoto', {
                'server': uploaded['server'],
                'photo': uploaded['photo'],
                'hash': uploaded['hash'],
            })
            photo = saved[0]
            return f"photo{photo['owner_id']}_{photo['id']}"
        except Exception as exc:  # сеть/5xx/пустой ответ — пробуем ещё раз
            last_error = f'{type(exc).__name__}: {exc}'
            if attempt < 4:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f'VK upload failed after 5 attempts: {last_error}')


def _save_manifest(manifest: dict) -> None:
    tmp = ART_MANIFEST_PATH.with_suffix('.tmp')
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(ART_MANIFEST_PATH)


def main() -> int:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--art-root', default=os.environ.get('BOGOSPIL_ART_ROOT', ''),
        help='Папка арт-проекта (в ней locations/, monsters/, events/)',
    )
    parser.add_argument('--force', action='store_true', help='Перезалить даже уже загруженные')
    parser.add_argument('--delay', type=float, default=0.8, help='Пауза между загрузками, сек')
    args = parser.parse_args()
    if not args.art_root:
        parser.error('Укажи --art-root или переменную окружения BOGOSPIL_ART_ROOT')
    if not settings.vk_token:
        parser.error('VK_TOKEN не задан в .env')
    art_root = Path(args.art_root)
    manifest = load_art_manifest()
    uploaded = skipped = 0
    failed: list[str] = []
    with httpx.Client(timeout=120) as client:
        for category in ('locations', 'monsters', 'events', 'tower'):
            for key, entry in manifest.get(category, {}).items():
                if entry.get('attachment') and not args.force:
                    skipped += 1
                    continue
                path = art_root / entry['file']
                if not path.is_file():
                    print(f'НЕТ ФАЙЛА {category}/{key}: {path}')
                    failed.append(key)
                    continue
                try:
                    attachment = upload_photo(client, path)
                except Exception as exc:
                    print(f'ОШИБКА {category}/{key}: {type(exc).__name__}: {exc}')
                    failed.append(key)
                    continue
                entry['attachment'] = attachment
                _save_manifest(manifest)
                uploaded += 1
                print(f'{category}/{key} -> {attachment}', flush=True)
                time.sleep(args.delay)
    print(f'Готово: загружено {uploaded}, пропущено {skipped}, ошибок {len(failed)}')
    if failed:
        print('Не загружены: ' + ', '.join(failed))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
