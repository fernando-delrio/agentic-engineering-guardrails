# Instalar, actualizar y otras herramientas

Vuelve al [README](../README.md).

## Instalar

```bash
claude plugin marketplace add fernando-delrio/agentic-engineering-guardrails
claude plugin install guardrails@agentic-engineering-guardrails
```

O desde Claude Code: `/plugin marketplace add fernando-delrio/agentic-engineering-guardrails` y `/plugin install guardrails@agentic-engineering-guardrails`. Reinicia Claude Code después.

El hook usa **Node** (`node` en el PATH, versión 22 o posterior).

### Otras herramientas

Probado de verdad solo en Claude Code. Para las demás, esto es lo que dice su documentación (consultada el 22/12/2026) y lo que se ha probado pasando a los hooks las entradas que documenta cada una:

| Herramienta | Qué carga | Bloquear Git | Pedir aprobación | Aprobar desde el chat | Probado dentro de la herramienta |
|---|---|---|---|---|---|
| **Codex** | El mismo `hooks/hooks.json` del plugin y los manifiestos compatibles con Claude. Hay que aceptar los hooks en `/hooks` | Sí | Sí, también con sus parches (`apply_patch`) | Mismo evento que Claude Code, sin probar | No |
| **Cursor** | Los hooks de `.claude/settings.json` del proyecto | Sí | Sí | Sin probar | No |
| **Windsurf** (Devin) | Los hooks de `.claude/settings.json` del proyecto | Sí | Sí | Sin probar | No |
| **Gemini CLI** | Su propia configuración; aún no hay adaptador | El hook lo reconoce; falta el adaptador | El hook lo reconoce; falta el adaptador | No | No |

En Cursor y Windsurf hay que copiar a mano los hooks de `hooks/hooks.json` al `.claude/settings.json` del proyecto, con la ruta del plugin. Los comandos, los agentes y las skills están escritos para Claude Code. Los scripts de Python funcionan igual en cualquier sitio.

**Para montarlo en un proyecto:** abre Claude Code en ese repositorio y pide «monta los guardarraíles». La skill revisa lo que ya hay antes de crear nada y no borra reglas sin moverlas antes a `docs/`.

## Actualizar

1. Sube `version` en [.claude-plugin/plugin.json](../.claude-plugin/plugin.json).
2. En cada ordenador:
   ```bash
   claude plugin marketplace update agentic-engineering-guardrails
   claude plugin update guardrails@agentic-engineering-guardrails
   ```

Antes de subir, valida y prueba el hook:

```bash
python scripts/pruebas.py              # todas las pruebas del plugin, a la vez
python scripts/incidentes.py .         # ningún incidente aceptado en rojo
python scripts/suite.py                # última medida con modelo; --ejecutar la repite y gasta uso
claude plugin validate .
claude plugin validate skills
claude plugin validate agents
printf '%s' '{"tool_input":{"command":"git commit -m x"}}' | node hooks/bloquear-git.js; echo "salida $?"   # tiene que dar 2
printf '%s' '{"tool_input":{"command":"git status"}}' | node hooks/bloquear-git.js; echo "salida $?"       # tiene que dar 0
```

## Estructura

```text
.claude-plugin/        plugin.json y marketplace.json
assets/                ciclo-aprendizaje.svg (el ciclo de aprendizaje, animado) y demo-hooks.svg (la salida real de los hooks)
hooks/                 hooks.json, bloquear-git.js, exigir-aprobacion.js, aprobar.js, registrar-evento.js, medir-uso.js, lecciones.js y el contrato (EVENTOS.md, evento.schema.json)
commands/              arranque.md, cierre.md, auditar.md, comprobar.md, escalera.md, mejorar.md, panel.md, fallo.md, incidente.md, suite.md y trazas.md
agents/                planner.md, implementer.md y reviewer.md
scripts/               auditar.py, comprobar.py, escalera.py, eventos.py, incidentes.py, mejorar.py, panel.py, pruebas.py, sin_lanzar.py, suite.py, trazas.py y anotaciones.py (solo biblioteca estándar)
evals/                 16 tareas con trampas y ultimo-resultado.json
tests/                 pruebas de los scripts y los hooks, y casos_bloquear_git.json
skills/
├── flujo-sdd/             SKILL.md + plantillas/
└── montar-guardarrailes/  SKILL.md + plantillas/
```
