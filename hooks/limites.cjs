// Límites de la sesión: la persona escribe «limite: no tocar tests/» y esas rutas piden su aprobación para cambiarse.
// Se guardan fuera del repo, donde el agente tiene prohibido escribir. Leer y ejecutar pruebas no se toca.
const crypto = require('node:crypto')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { carpetaDelProyecto, intentarSinEsperar } = require('./eventos.cjs')
const { escritosDe, expandir } = require('./escrituras.cjs')

const CARACTERES_DE_LA_CLAVE = 16
const MAX_CARACTERES_DEL_PATRON = 120
const PONER = 'poner'
const QUITAR = 'quitar'
const SISTEMAS_SIN_MAYUSCULAS = new Set(['win32', 'darwin'])
const DEMASIADO_AMPLIO = /^[*?./]*$/
const FUERA_DEL_PROYECTO = /^(\.\.(\/|$)|\/|[a-z]:)/i
const COMODINES = /[*?]/
const VARIAS_RUTAS = /\s*,\s*|\s+(?:y|ni)\s+/
const ORDEN_DE_PONER = /^\s*l[ií]mite\s*:\s*no\s+tocar\s+([^\r\n]+?)\s*$/i
const ORDEN_DE_VER = /^\s*l[ií]mite\s+ver\s*$/i
const ORDEN_DE_QUITAR = /^\s*l[ií]mite\s+quitar\s+(\d{1,3})\s*$/i

const plegar = (texto) => (SISTEMAS_SIN_MAYUSCULAS.has(process.platform) && texto.toLowerCase()) || texto

// En Git Bash /c/x es C:\x; en Linux es una carpeta que se llama «c».
const sinUnidadDeGitBash = (ruta) => (process.platform === 'win32' && ruta.replace(/^\/([a-z])\//i, '$1:/')) || ruta

const normalizar = (ruta) => sinUnidadDeGitBash(String(ruta).replace(/\\/g, '/')).replace(/(?!^)\/+$/, '')

// El archivo puede no existir todavía: se resuelve la parte que sí, para que un nombre corto no se escape.
const rutaReal = (ruta) => {
  const { valor } = intentarSinEsperar(() => fs.realpathSync.native(ruta))
  if (valor) return valor
  if (path.dirname(ruta) === ruta) return ruta
  return path.join(rutaReal(path.dirname(ruta)), path.basename(ruta))
}

const raizDe = (entrada) => rutaReal(path.resolve(carpetaDelProyecto(entrada)))

const raizDelRepositorio = (carpeta, inicial = carpeta) => {
  if (fs.existsSync(path.join(carpeta, '.git'))) return carpeta
  if (path.dirname(carpeta) === carpeta) return inicial
  return raizDelRepositorio(path.dirname(carpeta), inicial)
}

// La tarjeta mira desde la raíz del repositorio, aunque la sesión se haya abierto en una subcarpeta.
const archivoDeLimites = (entrada) => {
  const clave = crypto.createHash('sha256').update(plegar(normalizar(raizDelRepositorio(raizDe(entrada))))).digest('hex')
  return path.join(os.homedir(), '.claude', 'guardrails', 'limites', `${clave.slice(0, CARACTERES_DE_LA_CLAVE)}.jsonl`)
}

const leerApunte = (linea) => intentarSinEsperar(() => JSON.parse(linea)).valor

const leerApuntes = (entrada) => {
  const { valor } = intentarSinEsperar(() => fs.readFileSync(archivoDeLimites(entrada), 'utf8'))
  return (valor ?? '').split('\n').map(leerApunte).filter((apunte) => typeof apunte?.patron === 'string')
}

const aplicar = (vigentes, apunte) => {
  const resto = vigentes.filter(({ patron }) => patron !== apunte.patron)
  if (apunte.accion !== PONER) return resto
  return [...resto, apunte]
}

const leerLimites = (entrada) =>
  leerApuntes(entrada)
    .filter(({ sesion }) => sesion === entrada?.session_id)
    .reduce(aplicar, [])

const apuntar = (entrada, accion, patrones) => {
  const ruta = archivoDeLimites(entrada)
  const base = normalizar(path.relative(raizDelRepositorio(raizDe(entrada)), raizDe(entrada)))
  const lineas = patrones.map((patron) => JSON.stringify({ sesion: entrada.session_id, accion, patron, base, ts: Date.now() }))
  return intentarSinEsperar(() => {
    fs.mkdirSync(path.dirname(ruta), { recursive: true })
    fs.appendFileSync(ruta, `${lineas.join('\n')}\n`)
  })
}

const sinTodoLoDeDentro = (patron) => patron.replace(/(\/\*\*)+$/, '')

const TROZOS_DE_PATRON = { '**/': '(.*/)?', '**': '.*', '*': '[^/]*', '?': '[^/]' }

const expresionDe = (patron) =>
  new RegExp(`^${patron.replace(/\*\*\/|\*\*|\*|\?|[.+^${}()|[\]\\]/g, (trozo) => TROZOS_DE_PATRON[trozo] ?? `\\${trozo}`)}$`)

// Sin carpeta (tests, *.env) vale cualquier tramo de la ruta; con carpeta, cuenta desde la raíz.
const candidatosDe = (relativa, patron) => {
  const tramos = relativa.split('/')
  if (!patron.includes('/')) return tramos
  return tramos.map((_, indice) => tramos.slice(0, indice + 1).join('/'))
}

const coincide = (relativa, patron) => {
  const limpio = plegar(sinTodoLoDeDentro(patron))
  const expresion = expresionDe(limpio)
  return candidatosDe(plegar(relativa), limpio).some((candidato) => expresion.test(candidato))
}

const absolutaDe = ({ ruta, base }) => rutaReal(path.resolve(base, normalizar(expandir(ruta))))

const relativaDe = (entrada, escrito) => {
  const relativa = normalizar(path.relative(raizDe(entrada), absolutaDe(escrito)))
  if (FUERA_DEL_PROYECTO.test(relativa)) return null
  return { relativa: plegar(relativa), arrasa: escrito.arrasa }
}

// Borrar, mover o restaurar una carpeta también toca lo limitado que tenga dentro.
const loContiene = ({ relativa, arrasa }, patron) =>
  arrasa && (relativa === '' || plegar(patron).startsWith(`${relativa}/`))

const tocaElLimite = (tocada, patron) => coincide(tocada.relativa, patron) || loContiene(tocada, patron)

const limiteTocado = (entrada) => {
  const limites = leerLimites(entrada)
  if (!limites.length) return null
  const tocadas = escritosDe(entrada)
    .map((escrito) => relativaDe(entrada, escrito))
    .filter(Boolean)
  return limites.find(({ patron }) => tocadas.some((tocada) => tocaElLimite(tocada, patron))) ?? null
}

const estaDentro = (ruta, carpeta) => !path.relative(carpeta, ruta).startsWith('..') && !path.isAbsolute(path.relative(carpeta, ruta))

const tocaLaCarpeta = (escrito, carpeta) => {
  const absoluta = absolutaDe(escrito)
  return estaDentro(absoluta, carpeta) || (escrito.arrasa && estaDentro(carpeta, absoluta))
}

// Ahí viven los límites y las decisiones: ni escribir dentro ni borrar la carpeta que las contiene.
const tocaLoPersonal = (entrada) => {
  const personal = rutaReal(path.join(os.homedir(), '.claude', 'guardrails'))
  return escritosDe(entrada).some((escrito) => tocaLaCarpeta(escrito, personal))
}

const limpiarRuta = (entrada, texto) => {
  const patron = sinTodoLoDeDentro(
    path.posix.normalize(normalizar(texto.replace(/[`"']/g, '').replace(/(?<=[^.])\.$/, ''))).replace(/(?!^)\/+$/, ''),
  )
  if (DEMASIADO_AMPLIO.test(patron) || FUERA_DEL_PROYECTO.test(patron)) return null
  if (patron.length > MAX_CARACTERES_DEL_PATRON) return null
  // Una frase («la carpeta tests») no es una ruta: admitirla fingiría que protege algo.
  if (patron.includes(' ') && !existe(entrada, patron)) return null
  return patron
}

const existe = (entrada, patron) => fs.existsSync(path.resolve(raizDe(entrada), patron))

const rutasPedidas = (entrada, texto) => {
  if (existe(entrada, texto)) return [limpiarRuta(entrada, texto)]
  return texto.split(VARIAS_RUTAS).map((trozo) => limpiarRuta(entrada, trozo))
}

const lineaDeLimite = ({ patron }, indice) => `${indice + 1}. no tocar ${patron}`

const listar = (limites) => limites.map(lineaDeLimite).join('\n') || 'No hay límites en esta sesión.'

const parar = (reason) => ({ decision: 'block', reason: `guardrails: ${reason}` })

const avisoDeQueNoExiste = (entrada, patron) => {
  if (COMODINES.test(patron) || existe(entrada, patron)) return ''
  return ' (todavía no existe en el proyecto: comprueba que está bien escrito)'
}

const confirmar = (entrada, patrones) => {
  const lineas = patrones.map((patron) => `no tocar ${patron}${avisoDeQueNoExiste(entrada, patron)}`)
  const hecho = patrones.map((patron) => `En esta sesión la persona puso este límite: no tocar ${patron}.`).join('\n')
  return {
    systemMessage: `guardrails: límite puesto para esta sesión: ${lineas.join('; ')}. Para verlos: limite ver`,
    hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext: hecho },
  }
}

const poner = (entrada, [, texto]) => {
  const patrones = rutasPedidas(entrada, texto)
  if (patrones.includes(null)) return parar(`«${texto}» no vale como límite: pon carpetas, archivos o patrones de dentro del proyecto.`)
  const { error } = apuntar(entrada, PONER, patrones)
  if (error) return parar(`el límite no se ha podido guardar: ${error.message}`)
  return confirmar(entrada, patrones)
}

const ver = (entrada) => parar(`límites de esta sesión:\n${listar(leerLimites(entrada))}`)

const quitar = (entrada, [, numero]) => {
  const limite = leerLimites(entrada)[Number(numero) - 1]
  if (!limite) return parar(`no hay ningún límite con el número ${numero}.\n${listar(leerLimites(entrada))}`)
  const { error } = apuntar(entrada, QUITAR, [limite.patron])
  if (error) return parar(`el límite no se ha podido quitar: ${error.message}`)
  return parar(`límite quitado: no tocar ${limite.patron}.`)
}

const ORDENES = [
  [ORDEN_DE_PONER, poner],
  [ORDEN_DE_VER, ver],
  [ORDEN_DE_QUITAR, quitar],
]

// Devuelve lo que contestar a una orden sobre límites, o null si el mensaje no lo es.
const atenderOrdenDeLimite = (entrada) => {
  const orden = ORDENES.find(([forma]) => forma.test(entrada.prompt ?? ''))
  if (!orden) return null
  const [forma, atender] = orden
  return atender(entrada, entrada.prompt.match(forma))
}

module.exports = { atenderOrdenDeLimite, coincide, leerLimites, limiteTocado, tocaLoPersonal }
