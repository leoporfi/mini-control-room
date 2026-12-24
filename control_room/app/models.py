"""Modelos de datos con SQLModel (ORM + Pydantic unificados).

Tablas del MVP:
- agents: inventario y estado de cada VM conectada
- bots: catálogo versionado de bots habilitados
- executions: auditoría completa de cada corrida
- execution_logs: trazabilidad cronológica (stdout/stderr/system)
- audit_events: registro inmutable de acciones (quién lanzó qué)
- alerts: historial de incidentes notificados por webhook
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlmodel import Field, SQLModel


class AgentStatus:
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    BUSY = "BUSY"


class ExecutionStatus:
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"


class AgentBase(SQLModel):
    name: str
    api_key_hash: str
    hostname: Optional[str] = None
    os: Optional[str] = None
    version: Optional[str] = None
    tags: Optional[str] = None  # JSON string o CSV
    status: str = AgentStatus.OFFLINE
    last_heartbeat_at: Optional[datetime] = None


class Agent(AgentBase, table=True):
    id: Optional[str] = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BotBase(SQLModel):
    name: str
    version: str
    entrypoint: str
    default_timeout_sec: int = 300
    is_active: bool = True


class Bot(BotBase, table=True):
    id: Optional[str] = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ExecutionBase(SQLModel):
    bot_id: str
    agent_id: Optional[str] = None
    status: str = ExecutionStatus.PENDING
    attempt: int = 1
    params_json: Optional[str] = None
    exit_code: Optional[int] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    error_summary: Optional[str] = None


class Execution(ExecutionBase, table=True):
    id: Optional[str] = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ExecutionLogBase(SQLModel):
    execution_id: str
    level: str = "INFO"
    source: str = "system"  # stdout | stderr | system
    message: str


class ExecutionLog(ExecutionLogBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AuditEventBase(SQLModel):
    actor: str  # user / api_key / system
    action: str  # RUN_JOB | CANCEL_JOB | REGISTER_AGENT | etc.
    target_type: str  # agent | bot | execution
    target_id: str
    detail_json: Optional[str] = None


class AuditEvent(AuditEventBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AlertBase(SQLModel):
    severity: str = "ERROR"  # INFO | WARN | ERROR | CRITICAL
    kind: str  # AGENT_OFFLINE | JOB_FAILED | TIMEOUT
    message: str
    sent_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None


class Alert(AlertBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))