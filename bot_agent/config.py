"""Configuración del Bot Agent con pydantic-settings.

Cada VM tiene sus propias variables de entorno (ver .env.example).
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    """Ajustes del Bot Agent (leídos del .env o del entorno)."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Conexión al Control Room (wss:// en prod con TLS)
    control_room_ws_url: str = "ws://localhost:8000/ws/agent"

    # Identidad del agente (única por VM)
    agent_name: str = "vm-dev-01"
    agent_api_key: str = "sk-agent-cambia_esto_por_vm_unica"

    # Capacidades declaradas al registrarse
    agent_tags: str = "windows,python,demo"

    # Heartbeat y tolerancia
    heartbeat_interval_sec: int = 15

    # Ejecución de bots
    bots_workdir: str = "./bots_workspace"
    default_bot_timeout_sec: int = 300
    default_max_retries: int = 2

    # Reconexión
    reconnect_initial_backoff_sec: float = 1.0
    reconnect_max_backoff_sec: float = 60.0

    # Logging
    agent_log_level: str = "INFO"


agent_settings = AgentSettings()