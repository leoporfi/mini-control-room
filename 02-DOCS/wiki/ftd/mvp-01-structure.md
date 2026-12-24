# FTD: MVP-01 — Estructura base del proyecto

**Estado:** ✅ Completado
**Carril:** FTD (un documento, una prueba por tarea)
**Rama:** `feat/mvp-01-structure`

---

## 1. Intención

Crear la estructura de carpetas base del proyecto **mini-control-room**, un `README.md` inicial con la visión del MVP y un archivo `.env.example` con las variables de entorno necesarias. Esto sienta la base para el Control Room (FastAPI) y el Bot Agent.

---

## 2. Alcance

**Incluye:**
- Carpetas: `control_room/app/`, `bot_agent/`, `bots_demo/hello_bot/`, `bots_demo/fail_bot/`, `tests/`
- `README.md` en la raíz con: diagrama mermaid, stack, cómo levantar, decisiones clave
- `.env.example` con variables para Control Room y Bot Agent
- `.gitignore` adecuado para Python/venv

**No incluye (fuera de alcance):**
- Código de `main.py`, `agent.py`, `models.py`, etc. (serán MVP-02 y MVP-03)
- `docker-compose.yml` (MVP-07)
- Tests reales (MVP-07)

---

## 3. Checklist de tareas

- [x] Crear árbol de carpetas según sección 5 del plan
- [x] Escribir `README.md` inicial (visión, diagrama, stack, cómo correr)
- [x] Escribir `.env.example` con variables documentadas
- [x] Verificar que la estructura compila (no hay código, solo carpetas y docs)

---

## 4. Evidencia

```
C:.
│   .env.example
│   .gitignore
│   .rsc.json
│   AGENTS.md
│   opencode.json
│   plan_mvp_control_room_bot_agent.md
│   README.md
│
├───control_room
│   └───app
├───bot_agent
├───bots_demo
│   ├───hello_bot
│   └───fail_bot
├───tests
├───01-TOOLS
│   └───_TEMPLATE
└───02-DOCS
    └───wiki
        ├───ftd
        │       mvp-01-structure.md
        ├───harness
        └───sdd
```

- `README.md` incluye diagrama Mermaid, stack, estructura, contrato WS, modelo de datos, cómo levantar, roadmap y 5 preguntas de defensa.
- `.env.example` documenta variables para Control Room (DB, JWT, CORS, alertas) y Bot Agent (WS URL, identity, heartbeat, timeouts, logging).

---

## 5. Próximo paso

MVP-02: Levantar Control Room en FastAPI con endpoints `/health`, `/agents`, `/bots`, `/executions` y WebSocket `/ws/agent`.