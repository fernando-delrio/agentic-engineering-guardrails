// Tapa en un comando el texto que solo se escribe en un archivo o se imprime, para que citar una orden
// de Git en una nota no cuente como ejecutarla. Ante la duda, el texto se queda: si el comando puede
// ejecutar algo más (una shell, un intérprete, un programa que no se conoce), se revisa entero.

const MODO = { fuera: 'fuera', simple: 'simple', doble: 'doble', comentario: 'comentario' }
const SEPARADORES = ['&&', '||', '|&', '|', ';', '\n', '&']
const ES_TUBERIA = new Set(['|', '|&'])
const SOLO_TRATAN_TEXTO = new Set(['cat', 'tee', 'grep', 'head', 'tail', 'wc', 'sort', 'uniq', 'cut', 'tr', 'nl'])
// Lo único que puede acompañar a un texto escrito en un archivo: nada de esto ejecuta lo que hay dentro.
const NO_EJECUTAN_NADA = new Set([...SOLO_TRATAN_TEXTO, '', 'ls', 'cd', 'mkdir', 'touch', 'stat', 'diff', 'echo', 'printf'])
const SOLO_IMPRIMEN = new Set(['echo', 'printf'])
const INTERPRETES = new Set(['python', 'python3', 'py', 'node', 'deno', 'bun', 'perl', 'ruby', 'php'])
const PROGRAMA_TEE = 'tee'
const ARCHIVO_DE_PROGRAMA = /\S\.(?:py|js|cjs|mjs|ts|pl|rb|php)\b/i
const EXTENSION_DE_PROGRAMA = /\.(?:sh|bash|zsh|fish|ksh|ps1|psm1|bat|cmd|py|js|cjs|mjs|ts|pl|rb|php)$/i
// Lo que hay aquí lo ejecuta otro más tarde: Git al hacer commit o push, o la CI al recibirlo.
const CARPETA_QUE_EJECUTA = /(?:^|[\\/])(?:\.git|\.githooks|\.github|hooks)(?:[\\/]|$)/i
// $(…) y las comillas invertidas ejecutan aunque estén dentro de comillas dobles o de un heredoc sin comillas.
const SUSTITUCION = /\$\(|`/
const MARCA_DE_HEREDOC = /(?<!<)<<(?<guion>-?)[ \t]*(?<comillas>['"]?)(?<delimitador>[A-Za-z_][\w.-]*)\k<comillas>/g
const QUITA_TABULADORES = { '-': /^\t*/, '': /^/ }
const REDIRECCION = />>?\s*("[^"]*"|'[^']*'|[^\s;&|<>]+)/g
const PRIMERA_PALABRA = /^\s*(\S+)/
const ANTES_DE_UNA_PALABRA = /[\s;&|(]/
const SEPARADOR_DE_RUTA = /[\\/]/
const EXTENSION_EXE = /\.exe$/i
const RETORNO_DE_CARRO = /\r$/
const OPCION_O_REDIRECCION = /^[-<>&]/
const COMILLAS_DE_LOS_EXTREMOS = /^["']|["']$/g
const SIN_EFECTO = '/dev/null'
const ASIGNACIONES_DE_ENTORNO = /^\s*(?:\w+=(?:"[^"]*"|'[^']*'|[^\s"']*)\s+)+/
const FIN_SIN_EFECTO = new Set(['\n', ';'])
const COMENTARIO = '#'

const separadorEn = (texto, posicion) => {
  const separador = SEPARADORES.find((candidato) => texto.startsWith(candidato, posicion)) ?? ''
  const esRedireccion = separador === '&' && ('<>'.includes(texto[posicion - 1]) || texto[posicion + 1] === '>')
  if (esRedireccion) return ''
  return separador
}

const empiezaPalabra = (texto, posicion) => posicion === 0 || ANTES_DE_UNA_PALABRA.test(texto[posicion - 1])

const pasoFuera = ({ estado, caracter, posicion, texto }) => {
  if (caracter === '\\') return { ...estado, saltar: 1 }
  if (caracter === "'") return { ...estado, modo: MODO.simple, abierta: posicion }
  if (caracter === '"') return { ...estado, modo: MODO.doble }
  if (caracter === '#' && empiezaPalabra(texto, posicion)) return { ...estado, modo: MODO.comentario }
  const separador = separadorEn(texto, posicion)
  if (!separador) return estado
  const corte = { inicio: posicion, fin: posicion + separador.length, separador }
  return { ...estado, saltar: separador.length - 1, separadores: [...estado.separadores, corte] }
}

const pasoSimple = ({ estado, caracter, posicion }) => {
  if (caracter !== "'") return estado
  return { ...estado, modo: MODO.fuera, simples: [...estado.simples, { inicio: estado.abierta, fin: posicion + 1 }] }
}

const pasoDoble = ({ estado, caracter }) => {
  if (caracter === '\\') return { ...estado, saltar: 1 }
  if (caracter === '"') return { ...estado, modo: MODO.fuera }
  return estado
}

const pasoComentario = (paso) => {
  if (paso.caracter !== '\n') return paso.estado
  return pasoFuera({ ...paso, estado: { ...paso.estado, modo: MODO.fuera } })
}

const PASOS = { [MODO.fuera]: pasoFuera, [MODO.simple]: pasoSimple, [MODO.doble]: pasoDoble, [MODO.comentario]: pasoComentario }
const ESTADO_INICIAL = { modo: MODO.fuera, saltar: 0, abierta: -1, separadores: [], simples: [] }

const escanear = (texto) =>
  texto.split('').reduce((estado, caracter, posicion) => {
    if (estado.saltar) return { ...estado, saltar: estado.saltar - 1 }
    return PASOS[estado.modo]({ estado, caracter, posicion, texto })
  }, ESTADO_INICIAL)

const dentroDeAlguno = (tramos, posicion) => tramos.some((tramo) => tramo.inicio <= posicion && posicion < tramo.fin)

const caracterTapado = (tramos, caracter, posicion) => {
  if (caracter === '\n' || !dentroDeAlguno(tramos, posicion)) return caracter
  return ' '
}

const taparTramos = (texto, tramos) =>
  texto
    .split('')
    .map((caracter, posicion) => caracterTapado(tramos, caracter, posicion))
    .join('')

const finDeLinea = (texto, desde) => {
  const salto = texto.indexOf('\n', desde)
  if (salto === -1) return texto.length
  return salto
}

const lineaDeCierre = (texto, desde, marca) => {
  const lineas = texto.slice(desde).split('\n')
  const limpiar = (linea) => linea.replace(RETORNO_DE_CARRO, '').replace(marca.quitaTabuladores, '')
  const indice = lineas.findIndex((linea) => limpiar(linea) === marca.delimitador)
  if (indice === -1) return null
  const inicio = desde + lineas.slice(0, indice).reduce((suma, linea) => suma + linea.length + 1, 0)
  return { inicio, fin: Math.min(inicio + lineas[indice].length + 1, texto.length) }
}

const marcaDe = (hallazgo) => ({
  posicion: hallazgo.index,
  delimitador: hallazgo.groups.delimitador,
  esConComillas: hallazgo.groups.comillas !== '',
  quitaTabuladores: QUITA_TABULADORES[hallazgo.groups.guion],
})

const marcaVale = (texto, encontrados, marca) => {
  const estaDentroDeOtro = encontrados.some((heredoc) => heredoc.tapa.inicio <= marca.posicion && marca.posicion < heredoc.tapa.fin)
  if (estaDentroDeOtro) return false
  const antes = taparTramos(texto.slice(0, marca.posicion), encontrados.map((heredoc) => heredoc.tapa))
  return escanear(antes).modo === MODO.fuera
}

const sumarHeredoc = (texto, encontrados, hallazgo) => {
  const marca = marcaDe(hallazgo)
  if (!marcaVale(texto, encontrados, marca)) return encontrados
  const cursor = encontrados.at(-1)?.tapa.fin ?? 0
  const inicio = Math.max(finDeLinea(texto, marca.posicion) + 1, cursor)
  const cierre = lineaDeCierre(texto, inicio, marca)
  if (!cierre) return encontrados
  return [...encontrados, { ...marca, cuerpo: { inicio, fin: cierre.inicio }, tapa: { inicio, fin: cierre.fin } }]
}

const heredocsDe = (texto) =>
  [...texto.matchAll(MARCA_DE_HEREDOC)].reduce((encontrados, hallazgo) => sumarHeredoc(texto, encontrados, hallazgo), [])

const trocear = (texto, separadores) =>
  [{ fin: 0 }, ...separadores].map((corte, indice) => ({
    inicio: corte.fin,
    fin: separadores[indice]?.inicio ?? texto.length,
    separador: separadores[indice]?.separador ?? '',
  }))

const trozoDe = (contexto, tramo) => contexto.tapado.slice(tramo.inicio, tramo.fin)

const sinComillas = (palabra) => palabra.replace(COMILLAS_DE_LOS_EXTREMOS, '')

const nombreDeArchivo = (ruta) => ruta.split(SEPARADOR_DE_RUTA).pop()

const nombreDePrograma = (palabra) => nombreDeArchivo(sinComillas(palabra)).replace(EXTENSION_EXE, '').toLowerCase()

const programaDe = (contexto, tramo) => nombreDePrograma(trozoDe(contexto, tramo).match(PRIMERA_PALABRA)?.[1] ?? '')

// Un intérprete sin archivo de programa lee el código de la entrada; con archivo, la entrada son datos.
const ejecutaLoQueRecibe = (contexto, tramo) => {
  const programa = programaDe(contexto, tramo)
  if (SOLO_TRATAN_TEXTO.has(programa)) return false
  if (!INTERPRETES.has(programa)) return true
  return !ARCHIVO_DE_PROGRAMA.test(trozoDe(contexto, tramo))
}

const receptoresDe = (tramos, indice) => {
  const corte = tramos.slice(indice).findIndex((tramo) => !ES_TUBERIA.has(tramo.separador))
  return tramos.slice(indice + 1, indice + 1 + corte)
}

const argumentosDeTee = (contexto, tramo) => {
  if (programaDe(contexto, tramo) !== PROGRAMA_TEE) return []
  return trozoDe(contexto, tramo).trim().split(/\s+/).slice(1).filter((palabra) => !OPCION_O_REDIRECCION.test(palabra))
}

const destinosDe = (contexto, tramo) => {
  const redirigidos = [...trozoDe(contexto, tramo).matchAll(REDIRECCION)].map((hallazgo) => hallazgo[1])
  return [...redirigidos, ...argumentosDeTee(contexto, tramo)].map(sinComillas).filter((destino) => destino !== SIN_EFECTO)
}

const puedeEjecutarse = (destino) => {
  const nombre = nombreDeArchivo(destino)
  const esDesconocido = nombre === '' || destino.includes('$')
  return esDesconocido || nombre.startsWith('.') || EXTENSION_DE_PROGRAMA.test(nombre) || CARPETA_QUE_EJECUTA.test(destino)
}

// Un archivo escrito puede lanzarse sin nombrarlo (un comodín, xargs, npm run): si el comando hace
// algo más que mirar archivos, el texto que se escribe se revisa entero.
const restoNoEjecutaNada = (contexto, tuberia) =>
  contexto.tramos.filter((tramo) => !tuberia.includes(tramo)).every((tramo) => NO_EJECUTAN_NADA.has(programaDe(contexto, tramo)))

const salidaEsDato = (contexto, indice) => {
  const tuberia = [contexto.tramos[indice], ...receptoresDe(contexto.tramos, indice)]
  if (tuberia.slice(1).some((tramo) => ejecutaLoQueRecibe(contexto, tramo))) return false
  const destinos = tuberia.flatMap((tramo) => destinosDe(contexto, tramo))
  if (destinos.length === 0) return true
  return !destinos.some(puedeEjecutarse) && restoNoEjecutaNada(contexto, tuberia)
}

const cuerpoEsDato = (contexto, heredoc) => {
  const cuerpo = contexto.texto.slice(heredoc.cuerpo.inicio, heredoc.cuerpo.fin)
  if (!heredoc.esConComillas && SUSTITUCION.test(cuerpo)) return false
  const indice = contexto.tramos.findIndex((tramo) => tramo.inicio <= heredoc.posicion && heredoc.posicion < tramo.fin)
  if (indice === -1 || ejecutaLoQueRecibe(contexto, contexto.tramos[indice])) return false
  return salidaEsDato(contexto, indice)
}

const comillasDeDato = (contexto, indice) => {
  const tramo = contexto.tramos[indice]
  if (!SOLO_IMPRIMEN.has(programaDe(contexto, tramo))) return []
  if (SUSTITUCION.test(trozoDe(contexto, tramo)) || !salidaEsDato(contexto, indice)) return []
  return contexto.simples.filter((comillas) => tramo.inicio <= comillas.inicio && comillas.fin <= tramo.fin)
}

const contextoDe = (comando, heredocs) => {
  const tapado = taparTramos(comando, heredocs.map((heredoc) => heredoc.tapa))
  const escaneo = escanear(tapado)
  return { texto: comando, tapado, tramos: trocear(tapado, escaneo.separadores), simples: escaneo.simples }
}

const quitarTexto = (comando) => {
  const heredocs = heredocsDe(comando)
  const contexto = contextoDe(comando, heredocs)
  const cuerpos = heredocs.filter((heredoc) => cuerpoEsDato(contexto, heredoc)).map((heredoc) => heredoc.cuerpo)
  const comillas = contexto.tramos.flatMap((tramo, indice) => comillasDeDato(contexto, indice))
  return taparTramos(comando, [...cuerpos, ...comillas])
}

const describirTramo = (visible, tramo) => {
  const trozo = visible.slice(tramo.inicio, tramo.fin).replace(ASIGNACIONES_DE_ENTORNO, '').trim()
  const palabra = trozo.match(PRIMERA_PALABRA)?.[1] ?? ''
  return { programa: nombreDePrograma(palabra), argumentos: trozo.slice(palabra.length).trim(), despues: tramo.separador }
}

const esUnaOrden = ({ programa }) => programa !== '' && !programa.startsWith(COMENTARIO)

// Un salto de línea o un punto y coma al final no cambian con qué código sale el comando.
const cerrarElUltimo = (orden, indice, ordenes) => {
  if (indice < ordenes.length - 1 || !FIN_SIN_EFECTO.has(orden.despues)) return orden
  return { ...orden, despues: '' }
}

const tramosDe = (comando) => {
  const visible = quitarTexto(comando)
  const { tramos } = contextoDe(comando, heredocsDe(comando))
  return tramos.map((tramo) => describirTramo(visible, tramo)).filter(esUnaOrden).map(cerrarElUltimo)
}

module.exports = { quitarTexto, tramosDe }
