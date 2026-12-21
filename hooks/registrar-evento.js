// Hook del plugin guardrails que traduce los eventos de Claude Code al contrato de evento.schema.json.
// Nunca bloquea nada: si no puede leer la entrada o escribir el apunte, deja seguir.
const { anotarEvento, leerEntrada } = require('./eventos.cjs')

const TRADUCCIONES = {
  SessionStart: (entrada) => ['session.start', { motivo: entrada.source ?? '' }],
  PreCompact: (entrada) => ['session.checkpoint', { motivo: `compactar:${entrada.trigger ?? ''}` }],
  SessionEnd: (entrada) => ['session.end', { motivo: entrada.reason ?? '' }],
  SubagentStart: () => ['agent.start', {}],
  SubagentStop: () => ['agent.end', {}],
  PreToolUse: (entrada) => ['tool.invoked', { herramienta: entrada.tool_name ?? '' }],
}

const registrar = async () => {
  const entrada = await leerEntrada()
  const traducir = TRADUCCIONES[entrada?.hook_event_name]
  if (!traducir) return
  anotarEvento(entrada, ...traducir(entrada))
}

registrar()
