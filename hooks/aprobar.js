// Hook UserPromptSubmit: la persona concede o niega una acción escribiendo «aprobar HUELLA» o «rechazar HUELLA».
// El mensaje tiene que ser solo eso, y la acción, de esta misma sesión.
const { anotarEvento, leerEntrada } = require('./eventos.cjs')
const { aprobar, pendientesDe, rechazar, visible } = require('./aprobaciones.cjs')

const ORDEN = /^\s*(aprobar|rechazar)\s+([0-9a-f]{8})\s*$/i

const RESPUESTAS = {
  aprobar: {
    decidir: aprobar,
    tipo: 'approval.granted',
    aviso: ({ accion }) => `guardrails: aprobado una sola vez, durante 15 minutos:\n${accion}`,
    contexto: 'La persona ha aprobado la acción. Repite exactamente la misma llamada, sin cambiar nada.',
  },
  rechazar: {
    decidir: rechazar,
    tipo: 'approval.denied',
    aviso: ({ accion }) => `guardrails: rechazado:\n${accion}`,
    contexto: 'La persona ha rechazado la acción. No la hagas ni busques otra forma de conseguir lo mismo.',
  },
}

const responder = (salida) => process.stdout.write(JSON.stringify(salida))

const atender = async () => {
  const entrada = await leerEntrada()
  const [, orden, huella] = (entrada?.prompt ?? '').match(ORDEN) ?? []
  if (!orden || entrada.agent_id) return
  const candidatas = pendientesDe(entrada).filter((pendiente) => visible(pendiente.huella) === huella.toLowerCase())
  if (candidatas.length !== 1) return responder({ decision: 'block', reason: `No hay ninguna acción pendiente con la huella ${huella} en esta sesión, o ha caducado.` })
  const [aprobacion] = candidatas
  const respuesta = RESPUESTAS[orden.toLowerCase()]
  respuesta.decidir(entrada, aprobacion)
  anotarEvento(entrada, respuesta.tipo, { huella: visible(aprobacion.huella), regla: aprobacion.regla })
  responder({
    systemMessage: respuesta.aviso(aprobacion),
    hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext: respuesta.contexto },
  })
}

atender()
