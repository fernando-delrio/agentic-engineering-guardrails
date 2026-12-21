// Aprobaciones de un solo uso ligadas a una acción exacta. Las comparten exigir-aprobacion.js y aprobar.js.
// Cada una es un archivo en .guardrails/aprobaciones/, que solo escriben los hooks.
const crypto = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const { spawnSync } = require('node:child_process')
const { carpetaDeEstado, carpetaDelProyecto, intentarSinEsperar } = require('./eventos.cjs')

const CARPETA = 'aprobaciones'
const LARGO_VISIBLE = 8
const MILISEGUNDOS_DE_VALIDEZ = 15 * 60 * 1000
const PENDIENTE = 'pendiente'
const APROBADA = 'aprobada'

const carpetaDeAprobaciones = (entrada) => path.join(carpetaDeEstado(entrada), CARPETA)

const rutaDe = (entrada, huella, estado) => path.join(carpetaDeAprobaciones(entrada), `${huella}.${estado}.json`)

const ramaActual = (entrada) => {
  const opciones = { cwd: entrada.cwd || carpetaDelProyecto(entrada), encoding: 'utf8' }
  // Sin rama (HEAD suelto) vale el commit; en un repositorio sin commits solo responde symbolic-ref.
  const [rama, commit] = [['symbolic-ref', '-q', 'HEAD'], ['rev-parse', '-q', '--verify', 'HEAD']]
    .map((orden) => spawnSync('git', orden, opciones).stdout?.trim())
  return rama || commit || ''
}

// La descripción la escribe el agente y no cambia lo que se ejecuta: fuera de la huella.
const parametrosDe = ({ tool_input: { description, ...parametros } = {} }) => parametros

const calcularHuella = (entrada) => {
  const accion = [entrada.session_id, entrada.tool_name, parametrosDe(entrada), entrada.cwd, ramaActual(entrada)]
  return crypto.createHash('sha256').update(JSON.stringify(accion)).digest('hex')
}

const resumenDe = (entrada) => entrada.tool_input?.command ?? JSON.stringify(parametrosDe(entrada))

const guardar = (entrada, estado, aprobacion) => {
  fs.mkdirSync(carpetaDeAprobaciones(entrada), { recursive: true })
  fs.writeFileSync(rutaDe(entrada, aprobacion.huella, estado), JSON.stringify(aprobacion), 'utf8')
}

const leerTodas = (entrada, estado) => {
  const { valor: nombres } = intentarSinEsperar(() => fs.readdirSync(carpetaDeAprobaciones(entrada)))
  return (nombres ?? [])
    .filter((nombre) => nombre.endsWith(`.${estado}.json`))
    .map((nombre) => JSON.parse(fs.readFileSync(path.join(carpetaDeAprobaciones(entrada), nombre), 'utf8')))
}

const estaVigente = ({ ts }) => Date.now() - ts <= MILISEGUNDOS_DE_VALIDEZ

const borrar = (entrada, huella, estado) => intentarSinEsperar(() => fs.unlinkSync(rutaDe(entrada, huella, estado)))

const borrarCaducadas = (entrada) => {
  for (const estado of [PENDIENTE, APROBADA]) {
    const caducadas = leerTodas(entrada, estado).filter((aprobacion) => !estaVigente(aprobacion))
    caducadas.forEach(({ huella }) => borrar(entrada, huella, estado))
  }
}

const pedir = (entrada, regla) => {
  const aprobacion = {
    huella: calcularHuella(entrada),
    sesion: entrada.session_id,
    regla,
    herramienta: entrada.tool_name,
    accion: resumenDe(entrada),
    ts: Date.now(),
  }
  guardar(entrada, PENDIENTE, aprobacion)
  return aprobacion
}

// Borrar el archivo es lo que gasta la aprobación: si dos llamadas compiten, solo una lo consigue.
const gastar = (entrada) => {
  borrarCaducadas(entrada)
  const huella = calcularHuella(entrada)
  return { huella, haySaldo: !borrar(entrada, huella, APROBADA).error }
}

const pendientesDe = (entrada) => {
  borrarCaducadas(entrada)
  return leerTodas(entrada, PENDIENTE).filter(({ sesion }) => sesion === entrada.session_id)
}

const aprobar = (entrada, aprobacion) => {
  guardar(entrada, APROBADA, { ...aprobacion, ts: Date.now() })
  borrar(entrada, aprobacion.huella, PENDIENTE)
}

const rechazar = (entrada, aprobacion) => borrar(entrada, aprobacion.huella, PENDIENTE)

const visible = (huella) => huella.slice(0, LARGO_VISIBLE)

module.exports = { aprobar, gastar, pedir, pendientesDe, rechazar, visible }
