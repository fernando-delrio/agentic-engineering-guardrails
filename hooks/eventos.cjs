// Apunta lo que hacen los agentes en .guardrails/eventos.jsonl según el contrato de evento.schema.json.
// Solo metadatos (quién, qué herramienta, cuándo, cuántos tokens): nunca el comando ni lo que devuelve,
// porque puede llevar credenciales o datos de clientes.
const fs = require('node:fs')
const path = require('node:path')
const CONTRATO = require('./evento.schema.json')

const VERSION_DEL_CONTRATO = 1
const CARPETA_DE_ESTADO = '.guardrails'
const ARCHIVO_DE_EVENTOS = 'eventos.jsonl'
const AGENTE_PRINCIPAL = 'principal'
const LARGO_DE_LA_SESION = 8

const TIENE_EL_TIPO = {
  string: (valor) => typeof valor === 'string',
  integer: (valor) => Number.isInteger(valor),
  number: (valor) => Number.isFinite(valor),
}

const intentarSinEsperar = (funcion) => {
  try {
    return { valor: funcion(), error: null }
  } catch (fallo) {
    return { valor: null, error: fallo }
  }
}

const leerEntrada = async () => {
  const texto = Buffer.concat(await Array.fromAsync(process.stdin)).toString('utf8')
  return intentarSinEsperar(() => JSON.parse(texto)).valor
}

const carpetaDelProyecto = (entrada) => process.env.CLAUDE_PROJECT_DIR || entrada?.cwd || process.cwd()

const carpetaDeEstado = (entrada) => path.join(carpetaDelProyecto(entrada), CARPETA_DE_ESTADO)

const cumpleElCampo = (campo, valor) => {
  if (!campo || !TIENE_EL_TIPO[campo.type](valor)) return false
  if (campo.enum && !campo.enum.includes(valor)) return false
  return !campo.maxLength || valor.length <= campo.maxLength
}

const cumpleElContrato = (evento) => {
  const { comun, [evento.tipo]: propio } = CONTRATO.$defs
  if (!propio || evento.tipo === 'comun') return false
  const campos = { ...propio.properties, ...comun.properties }
  const obligatorios = [...comun.required, ...propio.required]
  const estanTodos = obligatorios.every((nombre) => nombre in evento)
  return estanTodos && Object.entries(evento).every(([nombre, valor]) => cumpleElCampo(campos[nombre], valor))
}

const construirEvento = (entrada, tipo, datos) => ({
  v: VERSION_DEL_CONTRATO,
  ts: Date.now(),
  tipo,
  sesion: String(entrada?.session_id ?? '').slice(0, LARGO_DE_LA_SESION),
  agente: entrada?.agent_type || AGENTE_PRINCIPAL,
  agente_id: entrada?.agent_id ?? '',
  ...datos,
})

// Un apunte no puede parar al agente: si algo falla, no se escribe y se sigue.
const anotarEvento = (entrada, tipo, datos = {}) =>
  intentarSinEsperar(() => {
    const evento = construirEvento(entrada, tipo, datos)
    if (!cumpleElContrato(evento)) return
    fs.mkdirSync(carpetaDeEstado(entrada), { recursive: true })
    fs.appendFileSync(path.join(carpetaDeEstado(entrada), ARCHIVO_DE_EVENTOS), JSON.stringify(evento) + '\n', 'utf8')
  })

module.exports = { anotarEvento, carpetaDeEstado, carpetaDelProyecto, intentarSinEsperar, leerEntrada }
