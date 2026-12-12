from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.adapters.moderation.router import router

STATIC_DIR = Path(__file__).parent / 'static'


def create_moderation_app() -> FastAPI:
    '''Отдельное FastAPI-приложение панели модератора (свой процесс/порт).'''
    app = FastAPI(title='Богошпиль — панель модератора', version='0.1.0')
    app.include_router(router, prefix='/api')
    app.mount('/', StaticFiles(directory=STATIC_DIR, html=True), name='moderation')
    return app


app = create_moderation_app()
