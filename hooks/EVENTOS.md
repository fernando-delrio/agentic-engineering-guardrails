# Contrato de eventos, versión 1

Los hooks, `comprobar.py` y `tarjeta.py` escriben una línea JSON por evento en `.guardrails/eventos.jsonl`. El formato está en [evento.schema.json](evento.schema.json): un campo que no esté en la lista impide que se escriba el evento.

| Evento | Cuándo | Campos propios |
|---|---|---|
| `session.start`, `session.checkpoint`, `session.end` | La sesión empieza, compacta su contexto o termina | `motivo` |
| `agent.start`, `agent.end` | Entra o sale un subagente | |
| `tool.invoked` | Un agente va a usar una herramienta | `herramienta` |
| `tool.blocked` | Un hook la bloquea sin posibilidad de aprobarla | `herramienta`, `regla` |
| `approval.requested`, `granted`, `denied`, `used` | Una acción sensible pide, recibe, no recibe o gasta su aprobación | `huella`, `regla` |
| `check.executed` | `comprobar.py` ejecuta la prueba de un fallo | `fallo_id`, `nivel`, `resultado` |
| `tests.run` | Un agente ejecuta las pruebas del proyecto | `resultado`, `alcance` |
| `lesson.shown` | Se le enseñan a la persona lecciones pendientes de aprobar | `cantidad` |
| `card.shown` | El pre-push enseña la tarjeta antes de subir | `destino` (commit corto), `avisos` |
| `session.usage` | Termina una respuesta o la sesión. Una línea por modelo, con el total de la sesión hasta ese momento | `modelo`, `mensajes`, `entrada`, `salida`, `cache_escritura`, `cache_lectura` |
| `session.cost_estimate` | Lo mismo, si Claude Code ya ha guardado su estimación | `usd`, `fuente` |

Todos llevan `v`, `ts`, `tipo`, `sesion`, `agente` y `agente_id`.

## Lo que no se escribe

- **Comandos, rutas ni textos:** pueden llevar credenciales o datos personales.
- **Tokens o costes calculados por el plugin:** no hay tabla de precios propia.

## De dónde salen los tokens y el coste

`medir-uso.js` lee la transcripción que Claude Code guarda en tu equipo, y las de sus subagentes. Solo toma las cifras de uso, nunca el texto.

- **Tokens:** los que devolvió el proveedor en cada respuesta. Una respuesta en streaming ocupa varias líneas con la misma cifra, y se cuenta una vez. Comprobado el 22/12/2026 con Claude Code 2.1.331: coincide con lo que da `claude -p --output-format json`.
- **Coste:** la estimación de Claude Code a precio de lista. La guarda al cerrar cada tramo de la sesión (al salir o antes de reanudar), y el total es la suma. El tramo en curso no cuenta hasta que se cierra. Con una suscripción no es lo que pagas.
- **Límite:** el formato de la transcripción es interno de Claude Code y puede cambiar. Si cambia, no se apunta nada; no se inventa.

Los tokens de tu propia aplicación van en `registro_de_llamadas.py`, con lo que informe el proveedor.

`tool.invoked` dice que se pidió, no que terminara bien: el hook corre antes de la herramienta.

## OpenTelemetry

Todavía no hay exportador. Esta es la equivalencia prevista con las [convenciones para IA generativa](https://github.com/open-telemetry/semantic-conventions-genai), consultadas el 21/12/2026 y marcadas allí como «Development», así que pueden cambiar:

| Aquí | Allí |
|---|---|
| `sesion` | `gen_ai.conversation.id` |
| `agente` | `gen_ai.agent.name` |
| `tool.invoked` | Operación `execute_tool`, con `gen_ai.tool.name` |
| `agent.start` y `agent.end` | Una operación `invoke_agent` |
| `approval.*`, `tool.blocked`, `check.executed` | Eventos propios, con prefijo `guardrails.` |
