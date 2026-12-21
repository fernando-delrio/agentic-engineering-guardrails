# Contrato de eventos, versión 1

Los hooks y `comprobar.py` escriben una línea JSON por evento en `.guardrails/eventos.jsonl`. El formato está en [evento.schema.json](evento.schema.json): un campo que no esté en la lista impide que se escriba el evento.

| Evento | Cuándo | Campos propios |
|---|---|---|
| `session.start`, `session.checkpoint`, `session.end` | La sesión empieza, compacta su contexto o termina | `motivo` |
| `agent.start`, `agent.end` | Entra o sale un subagente | |
| `tool.invoked` | Un agente va a usar una herramienta | `herramienta` |
| `tool.blocked` | Un hook la bloquea sin posibilidad de aprobarla | `herramienta`, `regla` |
| `approval.requested`, `granted`, `denied`, `used` | Una acción sensible pide, recibe, no recibe o gasta su aprobación | `huella`, `regla` |
| `check.executed` | `comprobar.py` ejecuta la prueba de un fallo | `fallo_id`, `nivel`, `resultado` |

Todos llevan `v`, `ts`, `tipo`, `sesion`, `agente` y `agente_id`.

## Lo que no se escribe

- **Comandos, rutas ni textos:** pueden llevar credenciales o datos personales.
- **Tokens ni costes:** los hooks no los reciben, y una estimación parecería una medida. Los de tu propia aplicación van en `registro_de_llamadas.py`, con lo que informe el proveedor.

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
