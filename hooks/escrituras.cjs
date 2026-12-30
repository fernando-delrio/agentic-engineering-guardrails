// Qué archivos escribe una llamada: las herramientas de archivos lo dicen; de una orden de terminal se deduce.
// Es un freno para las órdenes corrientes, no un intérprete de shell: un script que escriba por dentro no se ve.
const os = require('node:os')
const path = require('node:path')
const { carpetaDelProyecto } = require('./eventos.cjs')
const { tramosDe } = require('./solo-texto.cjs')

const HERRAMIENTAS_DE_TERMINAL = /^(Bash|PowerShell|Shell|exec|run_shell_command)$/
const HERRAMIENTAS_DE_ARCHIVOS = /^(Edit|Write|MultiEdit|NotebookEdit)$/
const PALABRAS = /"[^"]*"|'[^']*'|>>?|[^\s"'>]+/g
const REDIRECCION = /^>>?$/
const OPCION = /^-/
const LINEA_PARTIDA = /[\\`]\r?\n/g
const DUPLICAR_SALIDA = /\d*>&(\d+|-)/g
const NUMERO_DE_SALIDA = /(^|\s)(?:\d|\*|&)(?=>)/g
const OTRAS_REDIRECCIONES = />[|&]/g
const SIN_DESTINO = /^(\/dev\/null|nul|\$null)$|\$/i
const HEREDOC = /^(.*?)<<-?[ \t]*(['"]?)(\w+)\2(.*)\n[\s\S]*?\n[ \t]*\3[ \t]*$/gm
const SHELL_QUE_LO_EJECUTA = /(^|[;&|(]\s*)(bash|sh|zsh|pwsh|powershell)(\.exe)?\b[^;&|]*$/
const PREFIJO_DE_ORDEN = /^(\(|\{|(then|do|else|sudo|env|time|nohup|command)\s+|if\s*\([^)]*\)\s*\{?|[A-Za-z_]\w*=\S*\s+)\s*/
const TODO_LO_DE_UNA_CARPETA = /(^|[\\/])\*+$/
const OPCIONES_CON_VALOR = /^-(value|encoding|erroraction|filter|include|exclude|itemtype)$/i
const OPCIONES_DE_RUTA = /^-(path|literalpath|filepath)$/i
const OPCION_DE_DESTINO = /^(-destination|-t)$/i

const CARPETA_PERSONAL = /^(~|\$HOME|\$env:USERPROFILE)(?=[\\/]|$)/i

const expandir = (ruta) => ruta.replace(CARPETA_PERSONAL, os.homedir())

const sinComillas = (palabra) => palabra.replace(/^["']|["']$/g, '')

const esOperando = (palabras) => (palabra, indice) => {
  const anterior = palabras[indice - 1] ?? ''
  if (REDIRECCION.test(palabra) || REDIRECCION.test(anterior)) return false
  return !OPCION.test(palabra) && !OPCIONES_CON_VALOR.test(anterior)
}

const operandosDe = (palabras) => palabras.filter(esOperando(palabras)).map((palabra) => sinComillas(palabra).replace(/[)}]+$/, ''))

const valoresDe = (palabras, opcion) =>
  palabras.filter((_, indice) => opcion.test(palabras[indice - 1] ?? '')).map(sinComillas)

const escribe = (rutas) => rutas.map((ruta) => ({ ruta, arrasa: false }))
const arrasa = (rutas) => rutas.map((ruta) => ({ ruta: ruta.replace(TODO_LO_DE_UNA_CARPETA, '$1') || '.', arrasa: true }))

const alBorrar = (palabras) => arrasa(operandosDe(palabras))
const alCambiar = (palabras) => escribe(operandosDe(palabras))

const alMover = (palabras) => {
  const operandos = operandosDe(palabras)
  return [...arrasa(operandos.slice(0, -1)), ...escribe(operandos.slice(-1))]
}

const alCopiar = (palabras) => {
  const destinos = valoresDe(palabras, OPCION_DE_DESTINO)
  if (destinos.length) return escribe(destinos)
  return escribe(operandosDe(palabras).slice(-1))
}

const alPonerContenido = (palabras) => {
  const nombradas = valoresDe(palabras, OPCIONES_DE_RUTA)
  if (nombradas.length) return escribe(nombradas)
  return escribe(operandosDe(palabras).slice(0, 1))
}

const alEditarEnSitio = (palabras) => {
  if (!palabras.some((palabra) => /^(-[a-z]*i|--in-place)/i.test(palabra))) return []
  const operandos = operandosDe(palabras)
  // Sin -e ni -f, el primer operando es la expresión de sed, no un archivo.
  if (palabras.some((palabra) => /^-[ef]$/.test(palabra))) return escribe(operandos)
  return escribe(operandos.slice(1))
}

const trasLasDosRayas = (palabras) => {
  const rayas = palabras.indexOf('--')
  if (rayas === -1) return operandosDe(palabras)
  return operandosDe(palabras.slice(rayas + 1))
}

const alCambiarDeRama = (palabras) => {
  if (palabras.some((palabra) => /^(-b|-B|-c|--orphan)$/.test(palabra))) return []
  return arrasa(trasLasDosRayas(palabras))
}

const alRestaurar = (palabras) => arrasa(operandosDe(palabras.filter((palabra, i) => !/^(--source|-s)$/.test(palabras[i - 1] ?? ''))))

const alQuitarDeGit = (palabras) => {
  if (palabras.includes('--cached')) return []
  return alBorrar(palabras)
}

const alLimpiar = (palabras) => {
  if (palabras.some((palabra) => /^(--dry-run|-[a-z]*n[a-z]*)$/.test(palabra))) return []
  const operandos = operandosDe(palabras)
  if (operandos.length) return arrasa(operandos)
  return arrasa(['.'])
}

const alResetear = (palabras) => {
  if (!palabras.includes('--hard')) return []
  return arrasa(['.'])
}

const GUARDAN_EL_TRABAJO = new Set([undefined, 'push', 'save'])

const alApartar = (palabras) => {
  if (!GUARDAN_EL_TRABAJO.has(operandosDe(palabras)[0])) return []
  return arrasa(['.'])
}

const QUE_CAMBIA_CON_GIT = {
  checkout: alCambiarDeRama,
  switch: alCambiarDeRama,
  restore: alRestaurar,
  rm: alQuitarDeGit,
  mv: alMover,
  clean: alLimpiar,
  reset: alResetear,
  stash: alApartar,
}

const sinOpcionesDeGit = (palabras) => {
  if (!/^-[Cc]$/.test(palabras[0] ?? '')) return palabras
  return sinOpcionesDeGit(palabras.slice(2))
}

const alUsarGit = (palabras) => {
  const [suborden, ...resto] = sinOpcionesDeGit(palabras)
  return QUE_CAMBIA_CON_GIT[suborden]?.(resto) ?? []
}

const repetir = (programas, accion) => Object.fromEntries(programas.map((programa) => [programa, accion]))

const QUE_ESCRIBE = {
  ...repetir(['rm', 'rmdir', 'unlink', 'del', 'erase', 'rd', 'ri', 'remove-item'], alBorrar),
  ...repetir(['mv', 'move', 'move-item', 'ren', 'rename-item'], alMover),
  ...repetir(['cp', 'copy', 'copy-item', 'cpi', 'install'], alCopiar),
  ...repetir(['set-content', 'sc', 'add-content', 'ac', 'clear-content', 'clc', 'out-file', 'new-item', 'ni'], alPonerContenido),
  ...repetir(['tee', 'touch', 'truncate'], alCambiar),
  sed: alEditarEnSitio,
  git: alUsarGit,
}

const sinPrefijos = (texto) => {
  const limpio = texto.replace(PREFIJO_DE_ORDEN, '')
  if (limpio === texto) return texto
  return sinPrefijos(limpio)
}

const ordenDe = ({ programa, argumentos }) => {
  const [primera = '', ...resto] = sinPrefijos(`${programa} ${argumentos}`).match(PALABRAS) ?? []
  return { programa: sinComillas(primera).toLowerCase(), palabras: resto }
}

const escritosPor = ({ programa, palabras }) => {
  const redirigidos = palabras.filter((_, indice) => REDIRECCION.test(palabras[indice - 1] ?? '')).map(sinComillas)
  return [...escribe(redirigidos), ...(QUE_ESCRIBE[programa]?.(palabras) ?? [])].filter(({ ruta }) => !SIN_DESTINO.test(ruta))
}

const entrarEn = (estado, destino) => ({ ...estado, base: path.resolve(estado.base, expandir(destino)), previa: estado.base })

const CAMBIOS_DE_CARPETA = {
  cd: (estado, destino) => (destino === '-' && { ...estado, base: estado.previa, previa: estado.base }) || entrarEn(estado, destino),
  pushd: (estado, destino) => ({ ...entrarEn(estado, destino), pila: [...estado.pila, estado.base] }),
  popd: (estado) => ({ ...estado, base: estado.pila.at(-1) ?? estado.base, pila: estado.pila.slice(0, -1) }),
}
const OTROS_NOMBRES_DE_CD = { sl: 'cd', chdir: 'cd', 'set-location': 'cd' }

// El «-» de «cd -» empieza como una opción: se busca aparte.
const destinoDe = (palabras) => palabras.find((palabra) => palabra === '-') ?? operandosDe(palabras)[0] ?? '.'

const recorrer = (estado, tramo) => {
  const orden = ordenDe(tramo)
  const cambiar = CAMBIOS_DE_CARPETA[OTROS_NOMBRES_DE_CD[orden.programa] ?? orden.programa]
  if (cambiar) return cambiar(estado, destinoDe(orden.palabras))
  const nuevos = escritosPor(orden).map((escrito) => ({ ...escrito, base: estado.base }))
  return { ...estado, escritos: [...estado.escritos, ...nuevos] }
}

// El cuerpo de un heredoc son datos, salvo que lo reciba una shell.
const sinCuerpos = (comando) =>
  comando.replace(HEREDOC, (entero, antes, _comillas, _marca, despues) => {
    if (SHELL_QUE_LO_EJECUTA.test(antes)) return entero
    return `${antes} ${despues}`
  })

const prepararOrden = (comando) =>
  sinCuerpos(String(comando).replace(LINEA_PARTIDA, ' '))
    .replace(DUPLICAR_SALIDA, ' ')
    .replace(NUMERO_DE_SALIDA, '$1')
    .replace(OTRAS_REDIRECCIONES, '>')

const escritosDeLaOrden = (entrada) => {
  const base = entrada.cwd || carpetaDelProyecto(entrada)
  const inicial = { base, previa: base, pila: [], escritos: [] }
  return tramosDe(prepararOrden(entrada.tool_input?.command ?? '')).reduce(recorrer, inicial).escritos
}

const escritosDe = (entrada) => {
  if (HERRAMIENTAS_DE_TERMINAL.test(entrada.tool_name)) return escritosDeLaOrden(entrada)
  const ruta = entrada.tool_input?.file_path ?? entrada.tool_input?.notebook_path
  if (!ruta || !HERRAMIENTAS_DE_ARCHIVOS.test(entrada.tool_name)) return []
  return [{ ruta, arrasa: false, base: entrada.cwd || carpetaDelProyecto(entrada) }]
}

module.exports = { HERRAMIENTAS_DE_TERMINAL, escritosDe, expandir }
