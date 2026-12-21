// Apunta qué agente entra, sale o es bloqueado, para el panel de /guardrails:panel.
// Solo se guardan metadatos (quién, qué herramienta, cuándo): nunca el comando ni lo que devuelve,
// porque puede llevar credenciales o datos de clientes.
const fs = require('node:fs')
const path = require('node:path')

const CARPETA_DE_ESTADO = '.guardrails'
const ARCHIVO_DE_EVENTOS = 'eventos.jsonl'
const AGENTE_PRINCIPAL = 'principal'

const intentarSinEsperar = (funcion) => {
  try {
    return { valor: funcion(), error: null }
  } catch (fallo) {
    return { valor: null, error: fallo }
  }
}

const carpetaDelProyecto = (entrada) => process.env.CLAUDE_PROJECT_DIR || entrada?.cwd || process.cwd()

const construirEvento = (entrada, extra = {}) => ({
  ts: Date.now(),
  evento: entrada?.hook_event_name ?? '',
  sesion: String(entrada?.session_id ?? '').slice(0, 8),
  agente: entrada?.agent_type || AGENTE_PRINCIPAL,
  agente_id: entrada?.agent_id ?? '',
  herramienta: entrada?.tool_name ?? '',
  ...extra,
})

const anotarEvento = (entrada, extra = {}) =>
  intentarSinEsperar(() => {
    const carpeta = path.join(carpetaDelProyecto(entrada), CARPETA_DE_ESTADO)
    fs.mkdirSync(carpeta, { recursive: true })
    const linea = JSON.stringify(construirEvento(entrada, extra)) + '\n'
    fs.appendFileSync(path.join(carpeta, ARCHIVO_DE_EVENTOS), linea, 'utf8')
  })

module.exports = { anotarEvento, intentarSinEsperar }
