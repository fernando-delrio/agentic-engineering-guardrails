// Hook SessionStart: lo que la persona anotó al leer las trazas, y luego aprobó, entra como contexto en la sesión siguiente.
// Solo los modos de los últimos días y como mucho tres: el contexto es escaso y lo viejo es ruido.
// Va en frases de hechos, no en órdenes, como pide la documentación de hooks de Claude Code.
// Lo que nadie ha aprobado se enseña a la persona (systemMessage), nunca al agente.
const { anotarEvento, leerEntrada } = require('./eventos.cjs')
const confianza = require('./confianza.cjs')
const { leerLimites } = require('./limites.cjs')

const { APROBADA, SIN_DECIDIR, estadoDe, fraseDe, huellaDe, visible } = confianza

const DIAS_DE_VIGENCIA = 30
const MILISEGUNDOS_POR_DIA = 24 * 60 * 60 * 1000
const MAX_LECCIONES = 3
const MAX_PENDIENTES_A_LA_VISTA = 5
const PALABRA_DE_VECES = { 1: 'vez' }
const PALABRA_DE_LECCIONES = { 1: 'lección anotada espera' }

const esReciente = ({ ts }) => Date.now() - ts <= DIAS_DE_VIGENCIA * MILISEGUNDOS_POR_DIA

const resumirModo = ([modo, anotaciones]) => {
  const ultima = anotaciones.toSorted((una, otra) => otra.ts - una.ts)[0]
  return { modo, veces: anotaciones.length, frase: fraseDe(ultima) }
}

const redactar = (lecciones) =>
  [
    `Errores que la persona ha visto repetirse en este proyecto en los últimos ${DIAS_DE_VIGENCIA} días, según .guardrails/anotaciones.jsonl:`,
    ...lecciones.map(({ modo, veces, frase }) => `- ${modo}, ${veces} ${PALABRA_DE_VECES[veces] ?? 'veces'}. La última: «${frase}»`),
  ].join('\n')

const textoDeLecciones = (aprobadas) => {
  const porModo = Object.entries(Object.groupBy(aprobadas, ({ modo }) => modo))
  const lecciones = porModo.map(resumirModo).toSorted((una, otra) => otra.veces - una.veces).slice(0, MAX_LECCIONES)
  if (!lecciones.length) return []
  return [redactar(lecciones)]
}

// Al compactar se resume la conversación: el límite se vuelve a decir como un hecho.
const textoDeLimites = (limites) => limites.map(({ patron }) => `En esta sesión la persona puso este límite: no tocar ${patron}.`)

const contextoDe = (limites, aprobadas) => {
  const textos = [...textoDeLimites(limites), ...textoDeLecciones(aprobadas)]
  if (!textos.length) return {}
  return { hookSpecificOutput: { hookEventName: 'SessionStart', additionalContext: textos.join('\n') } }
}

const lineaPendiente = (anotacion) => {
  const huella = visible(huellaDe(anotacion))
  return `- ${anotacion.modo}: «${fraseDe(anotacion)}»\n  Para que el agente la vea: aprobar ${huella} · Para descartarla: rechazar ${huella}`
}

const lineasDeLasQueFaltan = (pendientes) => {
  const faltan = pendientes.length - MAX_PENDIENTES_A_LA_VISTA
  if (faltan <= 0) return []
  return [`- y ${faltan} más: saldrán cuando decidas estas.`]
}

const avisoDe = (pendientes) => {
  if (!pendientes.length) return {}
  const cabecera = `guardrails: ${pendientes.length} ${PALABRA_DE_LECCIONES[pendientes.length] ?? 'lecciones anotadas esperan'} tu decisión; el agente no las ve hasta que las apruebes:`
  const lineas = pendientes.slice(0, MAX_PENDIENTES_A_LA_VISTA).map(lineaPendiente)
  return { systemMessage: [cabecera, ...lineas, ...lineasDeLasQueFaltan(pendientes)].join('\n') }
}

// La tarjeta de antes de subir cuenta cuántas veces se le ha pedido algo a la persona.
const apuntarEnsenadas = (entrada, ensenadas) => {
  confianza.registrarMostradas(entrada?.session_id, ensenadas.map(huellaDe))
  if (!ensenadas.length) return
  anotarEvento(entrada, 'lesson.shown', { cantidad: ensenadas.length })
}

const recordar = async () => {
  const entrada = await leerEntrada()
  const decisiones = confianza.leerDecisiones()
  const recientes = confianza.unicasPorHuella(confianza.leerAnotaciones(entrada).filter(esReciente))
  const porEstado = Object.groupBy(recientes, (anotacion) => estadoDe(decisiones, anotacion))
  const pendientes = porEstado[SIN_DECIDIR] ?? []
  apuntarEnsenadas(entrada, pendientes.slice(0, MAX_PENDIENTES_A_LA_VISTA))
  const salida = { ...avisoDe(pendientes), ...contextoDe(leerLimites(entrada), porEstado[APROBADA] ?? []) }
  if (!Object.keys(salida).length) return
  process.stdout.write(JSON.stringify(salida))
}

// Recordar no puede impedir que la sesión empiece: si algo falla, no se dice nada.
recordar().catch(() => {})
