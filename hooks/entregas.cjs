// Publicar una entrega (scripts/entrega.py) pide siempre la aprobación de una persona, que ve el mensaje exacto:
// lo que se enseña sale del archivo cuya huella va en la orden, no de lo que cuente el agente.
const crypto = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const { carpetaDeEstado, intentarSinEsperar } = require('./eventos.cjs')
const { HERRAMIENTAS_DE_TERMINAL } = require('./escrituras.cjs')
const { tramosDe } = require('./solo-texto.cjs')

const CARPETA = 'entrega'
const PROGRAMA = /entrega\.py\b/
const OPCION_DE_PUBLICAR = /--publ/
const LINEA_PARTIDA = /[\\`]\r?\n/g
const SUSTITUCION = /\$\(|`|<\(/
const PUBLICAR = /--publ/g
const HUELLA = /--publicar[\s=]+["']?([0-9a-f]{16})\b/
const SOLO_LEEN = /^(grep|rg|cat|echo|findstr|select-string|head|tail|less|more)$/i
const LARGO_DE_LA_HUELLA = 16
const MAX_CARACTERES = 12000
// Todo menos el salto de línea: con los demás, lo que se ve al aprobar no sería lo que se publica.
const INVISIBLES = /[^\P{C}\n\r\t]/gu
const LO_QUE_SE_APRUEBA =
  'Al aprobarlo se publica este mensaje y se autoriza a mantener al día la casilla de la CI de ese PR, y a desmarcar la de las pruebas si subes otro commit, hasta que se fusione.'

const soloLee = (texto) => SOLO_LEEN.test(texto.split(' ')[0]) && !SUSTITUCION.test(texto)

const textoQuePublica = (entrada) => {
  if (!HERRAMIENTAS_DE_TERMINAL.test(entrada.tool_name)) return null
  const tramos = tramosDe(String(entrada.tool_input?.command ?? '').replace(LINEA_PARTIDA, ''))
  const texto = tramos.map(({ programa, argumentos }) => `${programa} ${argumentos}`).filter((tramo) => !soloLee(tramo)).join('\n')
  // Se buscan por separado: el nombre del programa puede ir en una variable, en otro tramo que la opción.
  if (!PROGRAMA.test(texto) || !OPCION_DE_PUBLICAR.test(texto)) return null
  return texto
}

const carpetaDeEntregas = (entrada) => path.join(carpetaDeEstado(entrada), CARPETA)

const hayEntregas = (entrada) => fs.existsSync(carpetaDeEntregas(entrada))

const leerMensaje = (entrada, huella) => {
  const { valor: contenido } = intentarSinEsperar(() => fs.readFileSync(path.join(carpetaDeEntregas(entrada), `${huella}.md`)))
  if (!contenido) return null
  const suya = crypto.createHash('sha256').update(contenido).digest('hex').slice(0, LARGO_DE_LA_HUELLA)
  if (suya !== huella) return null
  return contenido.toString('utf8').replace(INVISIBLES, '\uFFFD')
}

const recortar = (mensaje) => {
  if (mensaje.length <= MAX_CARACTERES) return mensaje
  return `${mensaje.slice(0, MAX_CARACTERES)}\n[… el resto está en .guardrails/${CARPETA}: léelo antes de aprobar]`
}

// null si no publica nada; con «error» si publica algo que no se puede enseñar.
const entregaPedida = (entrada) => {
  const texto = textoQuePublica(entrada)
  if (!texto) return null
  // Con dos, la persona vería un mensaje y se publicaría también el otro.
  if (texto.match(PUBLICAR).length > 1) return { error: 'Publica una sola entrega por orden.' }
  const mensaje = leerMensaje(entrada, HUELLA.exec(texto)?.[1])
  if (!mensaje) return { error: 'No hay ningún mensaje de entrega con esa huella. Vuelve a proponerlo con entrega.py --proponer.' }
  return { nombre: 'publicar-entrega', detalle: `\n\n${recortar(mensaje)}\n${LO_QUE_SE_APRUEBA}` }
}

module.exports = { entregaPedida, hayEntregas }
