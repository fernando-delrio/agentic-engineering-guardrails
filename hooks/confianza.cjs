// .guardrails/anotaciones.jsonl se versiona: lo puede escribir quien clone el repo o el propio agente.
// Por eso solo entra en el contexto lo que una persona aprobó, y su decisión vive fuera del repo.
// La huella cubre todos los campos: si alguien cambia una lección aprobada, deja de estar aprobada.
const crypto = require('node:crypto')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { carpetaDeEstado, intentarSinEsperar } = require('./eventos.cjs')

const ARCHIVO_DE_ANOTACIONES = 'anotaciones.jsonl'
const CAMPOS_DE_LA_HUELLA = ['ts', 'clave', 'referencia', 'modo', 'primer_error', 'persona']
const LARGO_VISIBLE = 8
const MAX_CARACTERES_DE_LA_FRASE = 200
const MAX_CARACTERES_DEL_MODO = 40
const MODO_VALIDO = /^[a-z0-9]+(-[a-z0-9]+)*$/
// Saltos de línea, controles y caracteres invisibles: con ellos una lección podría inventarse líneas del aviso.
const INVISIBLES = /[\p{Cc}\p{Cf}]+/gu
const APROBADA = 'aprobada'
const RECHAZADA = 'rechazada'
const SIN_DECIDIR = 'sin-decidir'

const rutaPersonal = (nombre) => path.join(os.homedir(), '.claude', 'guardrails', nombre)
const rutaDeDecisiones = () => rutaPersonal('lecciones-decididas.jsonl')
const rutaDeMostradas = () => rutaPersonal('lecciones-mostradas.jsonl')

const leerObjetosJsonl = (ruta) => {
  if (!fs.existsSync(ruta)) return []
  const lineas = fs.readFileSync(ruta, 'utf8').split('\n').filter((linea) => linea.trim())
  return lineas.map((linea) => intentarSinEsperar(() => JSON.parse(linea)).valor)
}

// El modo es lo único que se enseña sin recortar: solo vale uno corto en kebab-case, como exige anotaciones.py.
const esModoValido = (modo) => typeof modo === 'string' && modo.length <= MAX_CARACTERES_DEL_MODO && MODO_VALIDO.test(modo)

const esAnotacion = (dato) => Number.isFinite(dato?.ts) && esModoValido(dato.modo) && typeof dato.primer_error === 'string'

const esDecision = (dato) => typeof dato?.huella === 'string' && [APROBADA, RECHAZADA].includes(dato.decision)

const leerAnotaciones = (entrada) => leerObjetosJsonl(path.join(carpetaDeEstado(entrada), ARCHIVO_DE_ANOTACIONES)).filter(esAnotacion)

// El mismo cálculo que huella_de en scripts/anotaciones.py: una prueba comprueba que coinciden.
const huellaDe = (anotacion) => {
  const campos = CAMPOS_DE_LA_HUELLA.map((campo) => anotacion[campo] ?? null)
  return crypto.createHash('sha256').update(JSON.stringify(campos)).digest('hex')
}

const visible = (huella) => huella.slice(0, LARGO_VISIBLE)

// Un texto de fuera sale en una sola línea, sin caracteres invisibles y con un largo máximo.
const enUnaLinea = (texto, maximo) => String(texto).replace(INVISIBLES, ' ').slice(0, maximo)

const fraseDe = (anotacion) => enUnaLinea(anotacion.primer_error, MAX_CARACTERES_DE_LA_FRASE)

// Dos líneas iguales en el archivo son la misma lección: cuenta la huella entera, no las líneas.
const unicasPorHuella = (anotaciones) => [...new Map(anotaciones.map((anotacion) => [huellaDe(anotacion), anotacion])).values()]

// Vale la última decisión de cada huella: la persona puede cambiar de opinión.
const leerDecisiones = () =>
  new Map(leerObjetosJsonl(rutaDeDecisiones()).filter(esDecision).map(({ huella, decision }) => [huella, decision]))

const estadoDe = (decisiones, anotacion) => decisiones.get(huellaDe(anotacion)) ?? SIN_DECIDIR

const anotarLinea = (ruta, dato) => {
  fs.mkdirSync(path.dirname(ruta), { recursive: true })
  fs.appendFileSync(ruta, `${JSON.stringify({ ts: Date.now(), ...dato })}\n`)
}

const guardarDecision = (huella, decision) => anotarLinea(rutaDeDecisiones(), { huella, decision })

// Solo se aprueba la huella entera que la persona ha visto en esta sesión: así nadie puede cambiar la lección
// por otra con las mismas ocho primeras letras entre que la persona la lee y escribe «aprobar».
const registrarMostradas = (sesion, huellas) => huellas.forEach((huella) => anotarLinea(rutaDeMostradas(), { sesion, huella }))

const leerMostradas = (sesion) =>
  new Set(leerObjetosJsonl(rutaDeMostradas()).filter((dato) => dato?.sesion === sesion).map(({ huella }) => huella))

module.exports = {
  APROBADA,
  RECHAZADA,
  SIN_DECIDIR,
  estadoDe,
  enUnaLinea,
  fraseDe,
  guardarDecision,
  huellaDe,
  leerAnotaciones,
  leerDecisiones,
  leerMostradas,
  registrarMostradas,
  unicasPorHuella,
  visible,
}
