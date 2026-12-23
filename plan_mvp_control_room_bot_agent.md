# Plan Técnico MVP: Control Room + Bot Agent ("Mini-A360 / SAM v2")

**Objetivo:** Construir en **3 semanas** un MVP funcional, auditable y defendible en entrevistas que replique el núcleo conceptual de Automation Anywhere (una sala de control central que orquesta y audita bots ejecutados por agentes livianos conectados desde cada VM).

**Regla de alcance:** *No es un clon comercial completo.* Es un portafolio técnico prolijo que demuestra arquitectura, comunicación en tiempo real, resiliencia, logs, alertas y criterios de seguridad/SOX.

## 1. Arquitectura de alto nivel

```
flowchart LR
  UI["Panel Web / API Docs"] --> CR["Control Room (FastAPI)"]
  CR <--> DB["Base de datos (SQLite / PostgreSQL)"]
  CR --> ALERT["Alertas (Webhook Telegram / Email)"]
  AG1["Bot Agent VM 1 (Python / Servicio)"] <-->|"WebSocket TLS (wss://)"| CR
  AG2["Bot Agent VM 2 (Python / Servicio)"] <-->|"WebSocket TLS (wss://)"| CR
  AG1 --> BOT1["Subproceso Bot A (venv / CLI)"]
  AG2 --> BOT2["Subproceso Bot B (venv / CLI)"]

```

**Decisión clave de red:** El **Bot Agent** siempre inicia la conexión *saliente* hacia el Control Room (`wss://`). Así no hace falta abrir puertos entrantes ni configurar reglas complejas de firewall en las máquinas virtuales.

## 2. Stack y dependencias tecnológicas mínimas

| Capa | Dependencia / Tecnología | Por qué se elige en el MVP | Evolución futura (Fase 2) | 
| ----- | ----- | ----- | ----- | 
| **Control Room (Backend)** | Python 3.11+ + **FastAPI** + `uvicorn` | REST API + WebSockets nativos + documentación Swagger/OpenAPI automática. | Separar scheduler en worker dedicado. | 
| **Base de datos** | **PostgreSQL** (o **SQLite** en semana 1) + `SQLModel` | Unifica modelos ORM y esquemas Pydantic con FastAPI; permite empezar rápido y pasar a PostgreSQL con Docker sin reescribir modelos. | Migraciones con `Alembic` y retención de logs. | 
| **Comunicación en tiempo real** | **WebSockets** (`websockets` en agente) | Canal bidireccional persistente para `heartbeat`, órdenes de ejecución y stream de logs. | Fallback HTTPS polling si hay proxy restrictivo. | 
| **Bot Agent (Cliente VM)** | Python 3.11+ + `subprocess` + `psutil` | Corre en Windows/Linux, controla timeouts y mata procesos colgados de forma limpia. | Reescribir en **Go** para distribuir un único binario `.exe`. | 
| **Ejecución de bots** | `venv` aislado o ejecutable CLI | Evita conflictos de librerías y permite correr scripts en Python o cualquier lenguaje. | Soporte para contenedores por bot. | 
| **Seguridad y secretos** | `pydantic-settings` + **JWT / API Key por agente** + `.env` | Evita credenciales en código y permite autenticar cada VM de forma individual. | Vault / Azure Key Vault + RBAC completo. | 
| **Observabilidad y alertas** | Logs JSON (`structlog` o `logging`) + `httpx` para webhook | Trazabilidad por `execution_id` y avisos inmediatos ante fallos o caídas de agente. | OpenTelemetry + Grafana / Prometheus. | 
| **Empaquetado / CI** | **Docker + Docker Compose** + **GitHub Actions** | Un comando (`docker compose up`) levanta Control Room + DB; validación básica automática. | Despliegue en Azure Container Apps / AWS. | 

## 3. Contrato mínimo de mensajes WebSocket (JSON)

Todos los mensajes incluyen `type`, `timestamp` (ISO-8601 UTC) y `agent_id`.

### Del Bot Agent → Control Room

* **`register`:** se autentica al conectarse y declara capacidades (hostname, OS, versión del agente, tags).

* **`heartbeat`:** cada 15 segundos informa estado (`IDLE` / `BUSY`), CPU/RAM básica y `execution_id` activo si lo hay.

* **`job_log`:** envía líneas de salida (`stdout` / `stderr`), nivel (`INFO`/`WARN`/`ERROR`) y `execution_id`.

* **`job_result`:** cierra la ejecución con estado final (`SUCCEEDED` / `FAILED` / `TIMEOUT` / `CANCELLED`), `exit_code`, duración y resumen de error.

### Del Control Room → Bot Agent

* **`run_job`:** ordena ejecutar un bot (`execution_id`, `bot_name`, `version`, `command`, `params`, `timeout_sec`, `max_retries`).

* **`cancel_job`:** solicita terminar un `execution_id` en curso.

* **`ping` / `ack`:** confirma recepción de registro o comandos críticos.

Ejemplo mínimo de `run_job`:

```
{
  "type": "run_job",
  "execution_id": "exec-20261220-001",
  "bot_name": "conciliacion_diaria",
  "version": "1.0.0",
  "command": ["python", "bots/conciliacion_diaria/main.py"],
  "params": { "fecha": "2026-12-20" },
  "timeout_sec": 300,
  "max_retries": 2
}

```

## 4. Modelo de datos mínimo (tablas SQL)

| Tabla | Campos clave | Propósito | 
| ----- | ----- | ----- | 
| **`agents`** | `id`, `name`, `api_key_hash`, `status` (`ONLINE`/`OFFLINE`/`BUSY`), `last_heartbeat_at`, `tags` | Inventario y estado real de cada VM conectada. | 
| **`bots`** | `id`, `name`, `version`, `entrypoint`, `default_timeout_sec`, `is_active` | Catálogo versionado de bots habilitados. | 
| **`executions`** | `id` (correlation ID), `bot_id`, `agent_id`, `status`, `attempt`, `params_json`, `exit_code`, `started_at`, `finished_at`, `error_summary` | Auditoría completa del ciclo de vida de cada corrida. | 
| **`execution_logs`** | `id`, `execution_id`, `level`, `source` (`stdout`/`stderr`/`system`), `message`, `created_at` | Trazabilidad cronológica para soporte y auditoría SOX. | 
| **`audit_events`** | `id`, `actor`, `action`, `target_type`, `target_id`, `detail_json`, `created_at` | Registro inmutable de quién lanzó, canceló o modificó un bot/agente. | 
| **`alerts`** | `id`, `severity`, `kind` (`AGENT_OFFLINE`/`JOB_FAILED`/`TIMEOUT`), `message`, `sent_at`, `resolved_at` | Historial de incidentes notificados por webhook. | 

## 5. Estructura de carpetas sugerida

```
mini-control-room/
  control_room/
    app/
      main.py              # FastAPI + rutas REST y endpoint WebSocket
      models.py            # Tablas y modelos SQLModel
      schemas.py           # Validación Pydantic de contratos JSON
      scheduler.py         # Monitor de heartbeats caídos y cola pendiente
      alerts.py            # Envío de webhook (Telegram/Teams/email)
      security.py          # Validación de API Key / tokens de agente
    Dockerfile
  bot_agent/
    agent.py               # Cliente WebSocket con reconexión exponencial
    runner.py              # Subprocesos aislados, timeout y captura de logs
    config.py              # Variables de entorno y credenciales
  bots_demo/
    hello_bot/main.py      # Bot exitoso de prueba
    fail_bot/main.py       # Bot que falla/tarda para demostrar timeout y alertas
  tests/
    test_api.py            # Pruebas básicas de endpoints y estados
  docker-compose.yml       # Levanta Control Room + PostgreSQL
  README.md                # Diagrama, decisiones de arquitectura y cómo correrlo

```

## 6. Plan de construcción realista (3 semanas, \~6–8 hs/semana)

### Semana 1 — Conectividad y ejecución básica

* **MVP-01:** Crear repositorio GitHub y estructura de carpetas con `README.md` inicial y archivo `.env.example`.

* **MVP-02:** Levantar **Control Room** en FastAPI con endpoints `/health`, `/agents`, `/bots`, `/executions` y endpoint WebSocket `/ws/agent`.

* **MVP-03:** Implementar **Bot Agent** en Python que se conecta, envía `register` + `heartbeat` cada 15 s y ejecuta `hello_bot` al recibir `run_job`.

### Semana 2 — Resiliencia, auditoría y alertas (tu diferencial real)

* **MVP-04:** Agregar `execution_id` (correlation ID), captura de `stdout`/`stderr` hacia `execution_logs`, **timeout** con cierre de proceso y lógica de **reintentos**.

* **MVP-05:** Implementar detector de agente caído (si pasan > 45 s sin `heartbeat`, pasa a `OFFLINE` y dispara **alerta** por webhook de Telegram o email) + registro en `audit_events`.

* **MVP-06:** Probar reconexión automática con *backoff* exponencial al cortar el Control Room o el agente durante una ejecución.

### Semana 3 — Empaquetado profesional y demo para entrevistas

* **MVP-07:** Agregar `docker-compose.yml` (Control Room + PostgreSQL), pruebas mínimas con `pytest` y workflow simple en GitHub Actions.

* **MVP-08:** Completar `README.md` con diagrama de arquitectura, decisiones de seguridad/SOX (qué falta para producción enterprise) y grabar un **video demo de 2 minutos** disparando un bot exitoso, un fallo con alerta y un corte de agente.

## 7. Checklist de defensa técnica en entrevistas (cómo trabajar con IA con criterio)

Antes de mostrar el repo en una entrevista, asegurate de poder responder con tus propias palabras:

1. ¿Por qué el agente abre el WebSocket hacia el Control Room y no al revés?

2. ¿Qué pasa con una ejecución en curso si el agente pierde red por 20 segundos o se cae la VM?

3. ¿Cómo evitás que dos ejecuciones dupliquen un proceso de negocio (idempotencia)?

4. ¿Cómo garantizás auditoría SOX (quién disparó qué, con qué parámetros, qué salió y cómo se protegen las credenciales)?

5. ¿Qué cambiarías si mañana pasaras de 5 VMs a 200 VMs (cola dedicada, múltiples réplicas del Control Room, agente compilado en Go)?