"""Esquemas Pydantic para validación de contratos JSON del Control Room."""

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


# --- Agent schemas ---


class AgentRegister(BaseModel):
    name: str
    hostname: Optional[str] = None
    os: Optional[str] = None
    version: Optional[str] = None
    tags: list[str] = Field(default_factory=list)


class AgentResponse(BaseModel):
    id: str
    name: str
    status: str
    last_heartbeat_at: Optional[datetime] = None
    created_at: datetime


class AgentHeartbeat(BaseModel):
    agent_id: str
    status: str  # IDLE | BUSY
    cpu_percent: Optional[float] = None
    ram_percent: Optional[float] = None
    execution_id: Optional[str] = None


# --- Bot schemas ---


class BotCreate(BaseModel):
    name: str
    version: str
    entrypoint: str
    default_timeout_sec: int = 300
    is_active: bool = True


class BotResponse(BaseModel):
    id: str
    name: str
    version: str
    entrypoint: str
    default_timeout_sec: int
    is_active: bool
    created_at: datetime


# --- Execution schemas ---


class ExecutionCreate(BaseModel):
    bot_id: str
    agent_id: Optional[str] = None
    params: dict[str, Any] = Field(default_factory=dict)
    timeout_sec: int = 300
    max_retries: int = 2


class ExecutionResponse(BaseModel):
    id: str
    bot_id: str
    agent_id: Optional[str] = None
    status: str
    attempt: int
    params_json: Optional[str] = None
    exit_code: Optional[int] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    error_summary: Optional[str] = None
    created_at: datetime


# --- WebSocket messages (contrato con Bot Agent) ---


class WSRegister(BaseModel):
    type: str = "register"
    agent_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    hostname: Optional[str] = None
    os: Optional[str] = None
    version: Optional[str] = None
    tags: list[str] = Field(default_factory=list)


class WSHeartbeat(BaseModel):
    type: str = "heartbeat"
    agent_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: str  # IDLE | BUSY
    cpu_percent: Optional[float] = None
    ram_percent: Optional[float] = None
    execution_id: Optional[str] = None


class WSJobLog(BaseModel):
    type: str = "job_log"
    agent_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    execution_id: str
    level: str = "INFO"
    source: str = "stdout"  # stdout | stderr | system
    message: str


class WSJobResult(BaseModel):
    type: str = "job_result"
    agent_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    execution_id: str
    status: str  # SUCCEEDED | FAILED | TIMEOUT | CANCELLED
    exit_code: Optional[int] = None
    duration_sec: Optional[float] = None
    error_summary: Optional[str] = None


class WSRunJob(BaseModel):
    type: str = "run_job"
    execution_id: str = Field(default_factory=lambda: str(uuid4()))
    bot_name: str
    version: str
    command: list[str]
    params: dict[str, Any] = Field(default_factory=dict)
    timeout_sec: int = 300
    max_retries: int = 2


class WSCancelJob(BaseModel):
    type: str = "cancel_job"
    execution_id: str


class WSPing(BaseModel):
    type: str = "ping"
    agent_id: str


class WSAck(BaseModel):
    type: str = "ack"
    agent_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# --- Health ---


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"