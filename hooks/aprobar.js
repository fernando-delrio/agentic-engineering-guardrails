// Hook UserPromptSubmit: la persona concede o niega una acción, o una lección anotada, escribiendo
// «aprobar HUELLA» o «rechazar HUELLA». El mensaje tiene que ser solo eso, y la acción, de esta misma sesión.
const { anotarEvento, leerEntrada } = require('./eventos.cjs')
const { aprobar, pendientesDe, rechazar, visible } = require('./aprobaciones.cjs')
const confianza = require('./confianza.cjs')
const { atenderOrdenDeLimite } = require('./limites.cjs')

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

// Una lección no se ejecuta: decidir sobre ella solo cambia lo que el agente verá en las sesiones siguientes.
const RESPUESTAS_DE_LECCION = {
  aprobar: {
    decision: confianza.APROBADA,
    aviso: 'guardrails: lección aprobada; el agente la verá desde la próxima sesión:',
    contexto: 'La persona ha aprobado una lección anotada para las próximas sesiones. No tienes que hacer nada más.',
  },
  rechazar: {
    decision: confianza.RECHAZADA,
    aviso: 'guardrails: lección descartada; el agente no la verá:',
    contexto: 'La persona ha descartado una lección anotada. No tienes que hacer nada más.',
  },
}

const responder = (salida) => process.stdout.write(JSON.stringify(salida))

const contestar = (aviso, contexto) =>
  responder({ systemMessage: aviso, hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext: contexto } })

const decidirAccion = (entrada, orden, aprobacion) => {
  const respuesta = RESPUESTAS[orden]
  respuesta.decidir(entrada, aprobacion)
  anotarEvento(entrada, respuesta.tipo, { huella: visible(aprobacion.huella), regla: aprobacion.regla })
  contestar(respuesta.aviso(aprobacion), respuesta.contexto)
}

// La persona decide sobre el texto que ha visto: si aún no se le ha enseñado, primero se le enseña.
const ensenarLeccion = (entrada, orden, anotacion) => {
  const huella = confianza.huellaDe(anotacion)
  confianza.registrarMostradas(entrada.session_id, [huella])
  const texto = `${anotacion.modo}: «${confianza.fraseDe(anotacion)}»`
  responder({ decision: 'block', reason: `Antes de decidir, esta es la lección:\n${texto}\nSi es esta, vuelve a escribir: ${orden} ${confianza.visible(huella)}` })
}

const decidirLeccion = (entrada, orden, anotacion) => {
  const huella = confianza.huellaDe(anotacion)
  if (!confianza.leerMostradas(entrada.session_id).has(huella)) return ensenarLeccion(entrada, orden, anotacion)
  const respuesta = RESPUESTAS_DE_LECCION[orden]
  confianza.guardarDecision(huella, respuesta.decision)
  contestar(`${respuesta.aviso}\n${anotacion.modo}: «${confianza.fraseDe(anotacion)}»`, respuesta.contexto)
}

const leccionesConHuella = (entrada, huella) =>
  confianza.unicasPorHuella(confianza.leerAnotaciones(entrada)).filter((anotacion) => confianza.visible(confianza.huellaDe(anotacion)) === huella)

const atender = async () => {
  const entrada = await leerEntrada()
  if (!entrada || entrada.agent_id) return
  const sobreLimites = atenderOrdenDeLimite(entrada)
  if (sobreLimites) return responder(sobreLimites)
  const [, orden, huella] = (entrada.prompt ?? '').toLowerCase().match(ORDEN) ?? []
  if (!orden) return
  const acciones = pendientesDe(entrada).filter((pendiente) => visible(pendiente.huella) === huella)
  if (acciones.length === 1) return decidirAccion(entrada, orden, acciones[0])
  const lecciones = leccionesConHuella(entrada, huella)
  if (lecciones.length === 1) return decidirLeccion(entrada, orden, lecciones[0])
  responder({ decision: 'block', reason: `No hay ninguna acción pendiente ni lección anotada con la huella ${huella} en esta sesión, o ha caducado.` })
}

atender()
