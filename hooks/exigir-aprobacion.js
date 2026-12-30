// Hook PreToolUse: las acciones sensibles del proyecto necesitan una aprobación ligada a esa acción exacta.
// Las acciones las pone acciones_sensibles en .guardrails/config.json. Los límites de la sesión y publicar una entrega
// se miran siempre.
// La huella cubre sesión, herramienta, parámetros, carpeta y rama: si algo cambia o pasan 15 minutos, se bloquea.
const fs = require('node:fs')
const path = require('node:path')
const { anotarEvento, carpetaDeEstado, intentarSinEsperar, leerEntrada } = require('./eventos.cjs')
const { gastar, pedir, visible } = require('./aprobaciones.cjs')
const { enUnaLinea } = require('./confianza.cjs')
const { leerLimites, limiteTocado, tocaLoPersonal } = require('./limites.cjs')
const { HERRAMIENTAS_DE_TERMINAL } = require('./escrituras.cjs')
const { entregaPedida, hayEntregas } = require('./entregas.cjs')
const { tramosDe } = require('./solo-texto.cjs')

// Cada herramienta llama distinto a su terminal: Claude Code y Codex, Bash o PowerShell; Cursor, Shell;
// Windsurf (Devin), exec; Gemini CLI, run_shell_command. Nombres tomados de su documentación el 22/12/2026.
const TERMINALES = 'Bash|PowerShell|Shell|exec|run_shell_command'
const REGLA_DE_LA_CONFIGURACION = {
  nombre: 'configuracion-del-arnes',
  herramienta: '.*',
  patron: '\\.guardrails[\\\\/]+config\\.json',
}
// El agente no puede mandarse a sí mismo el mensaje que aprueba (una tarea programada o un mensaje de otro agente
// también disparan UserPromptSubmit), ni tocar las decisiones sobre lecciones, que viven en ~/.claude/guardrails.
// Vale aunque el proyecto no tenga config.json, porque las lecciones existen sin acciones sensibles.
// Es un freno para las vías directas, no una frontera: la frontera es el sandbox (docs/EN-DETALLE.md).
const SE_APRUEBA_SOLO_SIEMPRE = /[\\/]\.claude[\\/]+guardrails(?=[\\/\s"']|$)|guardarDecision|registrarMostradas|\baprobar\s+[0-9a-f]{8}\b/i
const MAX_CARACTERES_DE_COMO_DESHACER = 120
// Las aprobaciones de acciones solo existen en un proyecto con reglas.
const SE_APRUEBA_SOLO_CON_REGLAS = /aprobaciones[\\/]|\.aprobada\.json/i

const MOTIVO_SIN_COMPROBAR = 'No se ha podido comprobar si la llamada toca un límite o una aprobación.'
const MOTIVO_DE_AUTOAPROBACION = 'Un agente no puede aprobar sus propias acciones ni lecciones.'

// Quitar un límite es de la persona: el agente tampoco puede mandarse ese mensaje ni abrir otra sesión que lo mande.
const ORDEN_DE_QUITAR_UN_LIMITE = /\bl[ií]mite\s+quitar\s+\d/i
const MANDAN_MENSAJES = /^(ScheduleWakeup|CronCreate|RemoteTrigger|SendMessage)$/
const SOLO_LEEN = new Set(['grep', 'rg', 'cat', 'echo', 'findstr', 'select-string', 'head', 'tail', 'less', 'more'])

const invocaElHookQueAprueba = ({ programa, argumentos }) => /^(node|nodejs|bun)$/.test(programa) && /aprobar\.js/.test(argumentos)

const isIntentoDeQuitarUnLimite = (entrada, texto) => {
  if (MANDAN_MENSAJES.test(entrada.tool_name)) return ORDEN_DE_QUITAR_UN_LIMITE.test(texto)
  if (!HERRAMIENTAS_DE_TERMINAL.test(entrada.tool_name)) return false
  const tramos = tramosDe(String(entrada.tool_input?.command ?? ''))
  if (tramos.some(invocaElHookQueAprueba)) return true
  return ORDEN_DE_QUITAR_UN_LIMITE.test(texto) && !tramos.every(({ programa }) => SOLO_LEEN.has(programa))
}

const isAutoaprobacion = (entrada, texto) =>
  SE_APRUEBA_SOLO_SIEMPRE.test(texto) || isIntentoDeQuitarUnLimite(entrada, texto) || tocaLoPersonal(entrada)

const reglaDelLimite = (entrada) => {
  const limite = limiteTocado(entrada)
  if (!limite) return null
  return { nombre: 'limite-de-sesion', detalle: `\nLímite de esta sesión: no tocar ${limite.patron}` }
}

const reglaAplicable = (entrada, reglas, texto) =>
  reglaDelLimite(entrada) ?? reglas.find(({ herramienta, patron }) => herramienta.test(entrada.tool_name) && patron.test(texto))

const leerPropias = (entrada) => {
  const ruta = path.join(carpetaDeEstado(entrada), 'config.json')
  if (!fs.existsSync(ruta)) return []
  return JSON.parse(fs.readFileSync(ruta, 'utf8')).acciones_sensibles ?? []
}

// Con entregas la configuración se protege aunque no haya acciones sensibles: dice qué demuestra cada casilla.
const leerReglas = (entrada) => {
  const propias = leerPropias(entrada)
  if (!propias.length && !hayEntregas(entrada)) return []
  return [...propias, REGLA_DE_LA_CONFIGURACION].map(({ nombre, patron, herramienta = TERMINALES, como_deshacer: comoDeshacer }) => ({
    nombre,
    comoDeshacer,
    patron: new RegExp(patron, 'i'),
    herramienta: new RegExp(`^(${herramienta})$`),
  }))
}

// Los valores tal cual, sin pasar por JSON: escapado, un tabulador se vuelve «\t» y la búsqueda no lo ve.
const textosDe = (valor) => {
  if (typeof valor === 'string') return [valor]
  if (valor && typeof valor === 'object') return Object.values(valor).flatMap(textosDe)
  return []
}

// De un archivo cuenta dónde se escribe, no lo que dice: un documento puede citar estas órdenes.
const textoRevisable = ({ tool_input: datos = {} }) =>
  datos.command ?? datos.file_path ?? datos.notebook_path ?? textosDe(datos).join('\n')

const denegar = (motivo, aviso) =>
  process.stdout.write(
    JSON.stringify({
      systemMessage: aviso,
      hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: motivo },
    }),
  )

const bloquearSinRemedio = (entrada, regla, motivo) => {
  anotarEvento(entrada, 'tool.blocked', { herramienta: entrada.tool_name, regla })
  denegar(motivo, `guardrails: ${motivo}`)
}

const lineaDeComoDeshacer = ({ comoDeshacer }) => {
  if (!comoDeshacer) return ''
  return `\nCómo se deshace: ${enUnaLinea(comoDeshacer, MAX_CARACTERES_DE_COMO_DESHACER)}`
}

const pedirAprobacion = (entrada, regla) => {
  const { huella, accion } = pedir(entrada, regla.nombre)
  const corta = visible(huella)
  anotarEvento(entrada, 'approval.requested', { huella: corta, regla: regla.nombre })
  denegar(
    `«${regla.nombre}» necesita la aprobación de una persona. No busques otra forma de hacerlo. Explica qué hace y por qué, pide que escriba en el chat «aprobar ${corta}» y espera su respuesta. Después repite exactamente la misma llamada.`,
    `guardrails: acción «${regla.nombre}» pendiente de tu aprobación\n${accion}${regla.detalle ?? ''}${lineaDeComoDeshacer(regla)}\nPara permitirla una sola vez, en los próximos 15 minutos, escribe: aprobar ${corta}\nPara negarla: rechazar ${corta}`,
  )
}

const revisar = async () => {
  const entrada = await leerEntrada()
  if (!entrada?.tool_name) return
  const texto = textoRevisable(entrada)
  const { valor: esSuya, error: errorAlMirar } = intentarSinEsperar(() => isAutoaprobacion(entrada, texto))
  if (errorAlMirar) return bloquearSinRemedio(entrada, 'limite-ilegible', MOTIVO_SIN_COMPROBAR)
  if (esSuya) return bloquearSinRemedio(entrada, 'autoaprobacion', MOTIVO_DE_AUTOAPROBACION)
  const { valor: reglas, error } = intentarSinEsperar(() => leerReglas(entrada))
  if (error) return bloquearSinRemedio(entrada, 'configuracion-ilegible', '.guardrails/config.json no se puede leer: lo tiene que arreglar una persona.')
  const entrega = entregaPedida(entrada)
  if (entrega?.error) return bloquearSinRemedio(entrada, 'publicar-entrega', entrega.error)
  if (!reglas.length && !leerLimites(entrada).length && !hayEntregas(entrada)) return
  if (SE_APRUEBA_SOLO_CON_REGLAS.test(texto)) return bloquearSinRemedio(entrada, 'autoaprobacion', MOTIVO_DE_AUTOAPROBACION)
  const regla = entrega ?? reglaAplicable(entrada, reglas, texto)
  if (!regla) return
  const { huella, haySaldo } = gastar(entrada)
  if (!haySaldo) return pedirAprobacion(entrada, regla)
  anotarEvento(entrada, 'approval.used', { huella: visible(huella), regla: regla.nombre })
}

revisar()
