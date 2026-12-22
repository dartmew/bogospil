from fastapi import FastAPI

from app.adapters.rest.api import router as players_router

app = FastAPI(title='Башня Сокровенных Небес', version='0.1.0')

app.include_router(players_router)


@app.get('/health')
async def health():
    return {'status': 'ok'}
