// Hook SessionStart: lo que la persona anotó al leer las trazas entra como contexto en la sesión siguiente.
// Solo los modos de los últimos días y como mucho tres: el contexto es escaso y lo viejo es ruido.
// Va en frases de hechos, no en órdenes, como pide la documentación de hooks de Claude Code.
const fs = require('node:fs')
const path = require('node:path')
const { carpetaDeEstado, intentarSinEsperar, leerEntrada } = require('./eventos.cjs')

const ARCHIVO_DE_ANOTACIONES = 'anotaciones.jsonl'
const DIAS_DE_VIGENCIA = 30
const MILISEGUNDOS_POR_DIA = 24 * 60 * 60 * 1000
const MAX_LECCIONES = 3
const MAX_CARACTERES_DE_LA_FRASE = 200
const PALABRA_DE_VECES = { 1: 'vez' }

const esAnotacion = (dato) =>
  Number.isFinite(dato?.ts) && typeof dato.modo === 'string' && typeof dato.primer_error === 'string'

const leerAnotaciones = (entrada) => {
  const ruta = path.join(carpetaDeEstado(entrada), ARCHIVO_DE_ANOTACIONES)
  if (!fs.existsSync(ruta)) return []
  const lineas = fs.readFileSync(ruta, 'utf8').split('\n').filter((linea) => linea.trim())
  return lineas.map((linea) => intentarSinEsperar(() => JSON.parse(linea)).valor).filter(esAnotacion)
}

const esReciente = ({ ts }) => Date.now() - ts <= DIAS_DE_VIGENCIA * MILISEGUNDOS_POR_DIA

const resumirModo = ([modo, anotaciones]) => {
  const ultima = anotaciones.toSorted((una, otra) => otra.ts - una.ts)[0]
  return { modo, veces: anotaciones.length, frase: ultima.primer_error.slice(0, MAX_CARACTERES_DE_LA_FRASE) }
}

const redactar = (lecciones) =>
  [
    `Errores que la persona ha visto repetirse en este proyecto en los últimos ${DIAS_DE_VIGENCIA} días, según .guardrails/anotaciones.jsonl:`,
    ...lecciones.map(({ modo, veces, frase }) => `- ${modo}, ${veces} ${PALABRA_DE_VECES[veces] ?? 'veces'}. La última: «${frase}»`),
  ].join('\n')

const recordar = async () => {
  const entrada = await leerEntrada()
  const recientes = leerAnotaciones(entrada).filter(esReciente)
  const porModo = Object.entries(Object.groupBy(recientes, ({ modo }) => modo))
  const lecciones = porModo.map(resumirModo).toSorted((una, otra) => otra.veces - una.veces).slice(0, MAX_LECCIONES)
  if (!lecciones.length) return
  const salida = { hookSpecificOutput: { hookEventName: 'SessionStart', additionalContext: redactar(lecciones) } }
  process.stdout.write(JSON.stringify(salida))
}

// Recordar no puede impedir que la sesión empiece: si algo falla, no se dice nada.
recordar().catch(() => {})
