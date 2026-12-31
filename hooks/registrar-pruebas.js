// Hook PostToolUse y PostToolUseFailure del plugin guardrails: apunta que un agente ha ejecutado las pruebas
// y cómo salieron, sin guardar el comando ni su salida. La tarjeta de antes de subir lo usa para saber qué
// está comprobado. Ante la duda no apunta nada: «sin dato» es mejor que un «pasa» falso.
const fs = require('node:fs')
const path = require('node:path')
const { anotarEvento, carpetaDeEstado, carpetaDelProyecto, intentarSinEsperar, leerEntrada } = require('./eventos.cjs')
const { tramosDe } = require('./solo-texto.cjs')

const PATRONES_POR_DEFECTO = [
  /^pytest\b/,
  /^py\.test\b/,
  /^(python3?|py)(\s+-X\s+\S+|\s+-[A-Za-z])*?\s+-m\s+(pytest|unittest)\b/,
  /^(npm|pnpm|yarn)\s+(run\s+)?test\b/,
  /^npx\s+(vitest|jest)\b/,
  /^(vitest|jest)\b/,
  /^(npx|pnpm exec|pnpm|yarn)\s+playwright\s+test\b(?!.*\s--ui)/,
  /^go\s+test\b/,
  /^cargo\s+test\b/,
  /^dotnet\s+test\b/,
  /^mvn\s+test\b/,
  /^(gradle|gradlew)\s+test\b/,
]
// Las pruebas de pantalla no cubren las unitarias: en verde no son «todas».
const SOLO_CUBRE_UNA_PARTE = /\bplaywright\b/
const LANZADOR = /^(uv|poetry|pipenv)\s+run\s+/
const NO_EJECUTA_PRUEBAS =
  /(^|\s)(--collect-only|--co|--help|-h|--version|-V|--listTests|--list|list|-list|--no-run|-DskipTests|-Dmaven\.test\.skip|--fixtures|--markers|--if-present|--setup-plan|--setup-only)(\s|=|$)/
// «Todas» solo si detrás no hay nada que pueda recortar: cualquier otra cosa cuenta como una parte.
const ARGUMENTO_QUE_NO_RECORTA =
  /^(-q|-v+|-s|-x|--silent|--verbose|--quiet|--color(=\S+)?|--tb=\S+|--maxfail=\d+|--coverage|--cov(-report)?(=\S+)?|--no-header|--run|--|-p|no:\S+|run|discover|tests?\/?|\.|\.\/\.\.\.)$/
const REDIRECCIONES = /\d*>>?\s*&?\S+/g
const SIN_PRUEBAS = [/no tests ran/i, /\bRan 0 tests\b/, /No tests found/i, /No test files found/i, /\b0 examples\b/]
const CARGO_SIN_PRUEBAS = /running 0 tests/
const CARGO_CON_PRUEBAS = /running [1-9]\d* tests?/
const ALGUNA_SALTADA = /\b\d+ skipped\b/
const ALGUNA_PASADA = /\bpassed\b/
// Playwright, Vitest y Jest: la línea del resumen entera, para no confundirla con algo que escriba la aplicación.
const RESUMEN_TODO_SALTADO = /^\s*(Tests:?\s+)?\d+ skipped(\s*\(\d+\)|, \d+ total)?\s*$/m
const NODE_SIN_NINGUNA_PASADA = /^(ℹ|#) pass 0\s*$/m
const NODE_CON_SALTADAS = /^(ℹ|#) (skipped|todo) [1-9]/m
const PAQUETE_SIN_PRUEBAS = /\[no test files\]/
const PAQUETE_PROBADO = /^ok\s/m
// pytest y unittest salen con 5 cuando no encuentran ninguna prueba.
const SALIDA_SIN_PRUEBAS_EN_PYTHON = /^Exit code 5\b/
const ES_DE_PYTHON = /^(pytest|py\.test|python|py)\b/
const RESULTADO_POR_EVENTO = { PostToolUse: 'pasa', PostToolUseFailure: 'falla' }
const LINEA_PARTIDA = /[\\`]\r?\n/g
const SIN_CIERRE = ''
const SI_LO_ANTERIOR_FALLA = '||'

const leerPatrones = (entrada) => {
  const ruta = path.join(carpetaDeEstado(entrada), 'config.json')
  const { valor, error } = intentarSinEsperar(() =>
    JSON.parse(fs.readFileSync(ruta, 'utf8')).pruebas.map((patron) => new RegExp(patron)),
  )
  if (error) return PATRONES_POR_DEFECTO
  return valor
}

// El código de salida solo es el de las pruebas si van las últimas, sin nada que lo tape ni las haga opcionales.
const tramoQueDecide = (tramos) => {
  const ultimo = tramos.at(-1)
  if (ultimo?.despues !== SIN_CIERRE) return null
  if (tramos.at(-2)?.despues === SI_LO_ANTERIOR_FALLA) return null
  return ultimo
}

const normalizarRuta = (ruta) =>
  ruta
    .replace(/^["']|["']$/g, '')
    .replace(/\\/g, '/')
    .replace(/^\/([a-z])\//i, '$1:/')
    .replace(/\/+$/, '')
    .toLowerCase()

const isEnUnaSubcarpeta = (tramos, entrada) => {
  const raiz = normalizarRuta(carpetaDelProyecto(entrada))
  return tramos.some(({ programa, argumentos }) => programa === 'cd' && normalizarRuta(argumentos) !== raiz)
}

const isSeleccionCompleta = (seleccion) =>
  seleccion
    .replace(REDIRECCIONES, ' ')
    .split(/\s+/)
    .filter(Boolean)
    .every((argumento) => ARGUMENTO_QUE_NO_RECORTA.test(argumento))

const alcanceDe = (seleccion, hayQueRecortar) => {
  if (hayQueRecortar || !isSeleccionCompleta(seleccion)) return 'parcial'
  return 'total'
}

const pruebasEjecutadas = (entrada, patrones) => {
  const comando = (entrada.tool_input?.command ?? '').replace(LINEA_PARTIDA, ' ')
  const tramos = tramosDe(comando)
  const tramo = tramoQueDecide(tramos)
  if (!tramo) return null
  const orden = `${tramo.programa} ${tramo.argumentos}`.replace(LANZADOR, '')
  const patron = patrones.find((candidato) => candidato.test(orden))
  if (!patron) return null
  const seleccion = orden.replace(patron, '')
  if (NO_EJECUTA_PRUEBAS.test(seleccion)) return null
  const hayQueRecortar = SOLO_CUBRE_UNA_PARTE.test(orden) || isEnUnaSubcarpeta(tramos, entrada)
  return { orden, alcance: alcanceDe(seleccion, hayQueRecortar) }
}

const isResumenSaltado = (orden, salida) =>
  RESUMEN_TODO_SALTADO.test(salida) || (ES_DE_PYTHON.test(orden) && ALGUNA_SALTADA.test(salida))

const isTodoSaltado = (orden, salida) =>
  (isResumenSaltado(orden, salida) && !ALGUNA_PASADA.test(salida)) ||
  (NODE_SIN_NINGUNA_PASADA.test(salida) && NODE_CON_SALTADAS.test(salida))

const isEjecucionVacia = (orden, salida) =>
  SIN_PRUEBAS.some((patron) => patron.test(salida)) ||
  (PAQUETE_SIN_PRUEBAS.test(salida) && !PAQUETE_PROBADO.test(salida)) ||
  (CARGO_SIN_PRUEBAS.test(salida) && !CARGO_CON_PRUEBAS.test(salida)) ||
  (SALIDA_SIN_PRUEBAS_EN_PYTHON.test(salida) && ES_DE_PYTHON.test(orden)) ||
  isTodoSaltado(orden, salida)

const resultadoDe = (entrada, orden) => {
  const salida = [entrada.tool_response?.stdout, entrada.tool_response?.stderr, entrada.error].filter(Boolean).join('\n')
  if (isEjecucionVacia(orden, salida)) return 'sin_pruebas'
  return RESULTADO_POR_EVENTO[entrada.hook_event_name]
}

// De fondo, pedido o porque se alargó, Claude Code responde antes de que las pruebas terminen.
const isEnCurso = (entrada) =>
  Boolean(
    entrada.is_interrupt ||
      entrada.tool_response?.interrupted ||
      entrada.tool_response?.backgroundTaskId ||
      entrada.tool_input?.run_in_background,
  )

const registrarPruebas = async () => {
  const entrada = await leerEntrada()
  if (!RESULTADO_POR_EVENTO[entrada?.hook_event_name] || isEnCurso(entrada)) return
  const pruebas = pruebasEjecutadas(entrada, leerPatrones(entrada))
  if (!pruebas) return
  anotarEvento(entrada, 'tests.run', { resultado: resultadoDe(entrada, pruebas.orden), alcance: pruebas.alcance })
}

registrarPruebas()
