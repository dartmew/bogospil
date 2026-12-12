from pathlib import Path
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / '.env', env_file_encoding='utf-8')

    postgres_user: str = 'bogospil'
    postgres_password: str = ''
    postgres_host: str = 'localhost'
    postgres_port: int = 5433
    postgres_db: str = 'bogospil'
    redis_url: str = 'redis://localhost:6379'
    vk_token: str = ''
    vk_client_secret: str = ''
    moderator_token: str = ''

    @property
    def database_url(self) -> str:
        return (
            f'postgresql+asyncpg://{self.postgres_user}:'
            f'{quote_plus(self.postgres_password)}@{self.postgres_host}:'
            f'{self.postgres_port}/{self.postgres_db}'
        )


settings = Settings()