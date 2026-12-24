"""Configuración de la aplicación con pydantic-settings.

Lee variables de entorno del archivo `.env` y del entorno del sistema.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ajustes del Control Room."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Servidor
    host: str = "0.0.0.0"
    port: int = 8000
    ws_path: str = "/ws/agent"

    # Base de datos
    # Dev: sqlite:///./control_room.db (driver incorporado de Python)
    # Prod: postgresql+asyncpg://user:pass@localhost:5432/control_room
    database_url: str = "sqlite:///./control_room.db"

    # Seguridad
    jwt_secret_key: str = "cambia_esto_por_un_secreto_largo_y_aleatorio_32_chars_min"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    admin_api_key: str = "sk-admin-cambia_esto_en_produccion"

    # CORS
    cors_allow_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:8000"]

    # Alertas
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    alert_email_to: str = ""


settings = Settings()