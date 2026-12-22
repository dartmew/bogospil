'''Нагрузочный тест REST API «Башня Сокровенных Небес» (Locust).

Перед запуском:
    1. Подними игровой сервер:  uvicorn app.main:app --reload --port 8000
    2. Убедись, что игрок TEST_VK_ID существует (создай через бота «Начать»).

Установка Locust (один раз):
    pip install locust

Запуск (из backend/):
    locust -f locustfile.py --headless -u 100 -r 20 -t 30s --host http://localhost:8000

Параметры:
    -u 100   — пик одновременных пользователей
    -r 20    — скорость нарастания (пользователей/сек)
    -t 30s   — длительность теста
    --host   — адрес сервера

Без --headless откроется веб-интерфейс Locust: http://localhost:8089

В отчёте смотрят на:
    Requests/s (RPS), Average latency, 50/95 перцентили, Failures (0).
'''

import os

from locust import HttpUser, between, task

TEST_VK_ID = int(os.environ.get('TEST_VK_ID', '858864694'))


class GameUser(HttpUser):
    '''Читающая нагрузка на профиль/инвентарь/навыки (3 запроса к БД на профиль).'''
    wait_time = between(0.05, 0.3)

    @task(4)
    def get_player(self):
        self.client.get(f'/players?vk_user_id={TEST_VK_ID}')

    @task(3)
    def get_inventory(self):
        self.client.get(f'/players/inventory?vk_user_id={TEST_VK_ID}')

    @task(2)
    def get_skills(self):
        self.client.get(f'/players/skills?vk_user_id={TEST_VK_ID}')

    @task(1)
    def get_health(self):
        self.client.get('/health')
