// Hook Stop y SessionEnd: suma los tokens que devolvió el proveedor en la transcripción de la sesión y de sus subagentes.
// Solo lee las cifras de uso, nunca el contenido de los mensajes. El formato de la transcripción es interno de
// Claude Code y puede cambiar entre versiones: lo que no se reconoce no se apunta.
const fs = require('node:fs')
const path = require('node:path')
const readline = require('node:readline')
const { anotarEvento, intentarSinEsperar, leerEntrada } = require('./eventos.cjs')

const MODELO_SINTETICO = '<synthetic>'
const CAMPOS_DE_USO = {
  entrada: 'input_tokens',
  salida: 'output_tokens',
  cache_escritura: 'cache_creation_input_tokens',
  cache_lectura: 'cache_read_input_tokens',
}

const archivosDeLaSesion = (transcripcion) => {
  const subagentes = path.join(path.dirname(transcripcion), path.basename(transcripcion, '.jsonl'), 'subagents')
  if (!fs.existsSync(subagentes)) return [transcripcion]
  const propios = fs.readdirSync(subagentes).filter((nombre) => nombre.endsWith('.jsonl'))
  return [transcripcion, ...propios.map((nombre) => path.join(subagentes, nombre))]
}

// Una respuesta en streaming ocupa varias líneas con el mismo id y la misma cifra: se cuenta una vez.
const apuntarMensaje = (cuenta, { message: mensaje }) => {
  if (!mensaje?.usage || !mensaje.model || mensaje.model === MODELO_SINTETICO) return
  cuenta.mensajes.set(mensaje.id, mensaje)
}

// Claude Code guarda el coste de cada tramo de la sesión al cerrarlo (al salir o antes de reanudar): el total es la suma.
const APUNTES = {
  assistant: (cuenta, dato) => apuntarMensaje(cuenta, dato),
  'cost-state': (cuenta, dato, archivo) => (cuenta.costes[archivo] = (cuenta.costes[archivo] ?? 0) + dato.totalCostUSD),
}

const apuntarLinea = (cuenta, linea, archivo) => {
  if (!linea.includes('"usage"') && !linea.includes('"cost-state"')) return
  const dato = intentarSinEsperar(() => JSON.parse(linea)).valor
  APUNTES[dato?.type]?.(cuenta, dato, archivo)
}

const recorrer = async (archivo, cuenta) => {
  const lineas = readline.createInterface({ input: fs.createReadStream(archivo, 'utf8'), crlfDelay: Infinity })
  for await (const linea of lineas) apuntarLinea(cuenta, linea, archivo)
}

const sumar = (mensajes, campo) => mensajes.reduce((total, { usage }) => total + (usage[campo] ?? 0), 0)

const resumirModelo = ([modelo, mensajes]) => ({
  modelo,
  mensajes: mensajes.length,
  ...Object.fromEntries(Object.entries(CAMPOS_DE_USO).map(([nuestro, suyo]) => [nuestro, sumar(mensajes, suyo)])),
})

const medir = async () => {
  const entrada = await leerEntrada()
  const transcripcion = entrada?.transcript_path
  if (!transcripcion || !fs.existsSync(transcripcion)) return
  const cuenta = { mensajes: new Map(), costes: {} }
  for (const archivo of archivosDeLaSesion(transcripcion)) await recorrer(archivo, cuenta)
  const porModelo = Object.groupBy([...cuenta.mensajes.values()], ({ model }) => model)
  Object.entries(porModelo).map(resumirModelo).forEach((datos) => anotarEvento(entrada, 'session.usage', datos))
  const coste = cuenta.costes[transcripcion]
  if (Number.isFinite(coste)) anotarEvento(entrada, 'session.cost_estimate', { usd: coste, fuente: 'claude-code' })
}

// Medir no puede molestar al agente: un archivo que no se puede leer se queda sin medir.
medir().catch(() => {})
