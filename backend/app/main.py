import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.adapters.rest.api import router as players_router

app = FastAPI(title='Башня Сокровенных Небес', version='0.1.0')

app.include_router(players_router)


@app.get('/health')
async def health():
    return {'status': 'ok'}


# В production-образе сюда копируется собранный Vite-фронтенд (frontend/dist).
# В локальном backend без сборки папки может не быть — тогда корень отдаёт 404.
FRONTEND_DIST = Path(os.getenv(
    'FRONTEND_DIST',
    str(Path(__file__).resolve().parents[2] / 'frontend' / 'dist'),
))
if FRONTEND_DIST.is_dir():
    app.mount('/', StaticFiles(directory=str(FRONTEND_DIST), html=True), name='frontend')
