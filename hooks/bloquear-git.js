const { anotarEvento } = require('./eventos.cjs')

// Hook PreToolUse del plugin guardrails: Git es de la persona.
// Por qué un hook y no una frase en CLAUDE.md: una frase se puede olvidar o saltar; esto se
// ejecuta antes de cada comando de Bash o PowerShell, lo lance Claude o cualquier subagente,
// y bloquea git add, git commit y git push. El agente prepara los cambios y da los comandos.

// Un valor puede llevar trozos entre comillas con espacios: "C:/ruta con espacios", user.name="Ana Ruiz".
const VALOR = `(?:[^\\s"']|"[^"]*"|'[^']*')+`
const OPCION_CON_VALOR_APARTE = `(?:-c|--(?:git-dir|work-tree|namespace|config-env|attr-source))\\s+${VALOR}`
const OPCION_SUELTA = `--?[\\w-]+(?:=${VALOR})?`
// stage es un alias de add que trae el propio Git.
const ORDEN_DE_GIT_RESERVADA = new RegExp(
  `\\bgit\\b(?:\\.exe)?["']?(?:\\s+(?:${OPCION_CON_VALOR_APARTE}|${OPCION_SUELTA}))*\\s+["']?(add|stage|commit|push)\\b`,
  'i',
)
const LINEA_PARTIDA = /[\\`]\r?\n/g

// Código de salida con el que Claude Code no ejecuta el comando y le enseña el motivo al agente.
const NO_EJECUTAR = 2

// Único sitio de este archivo que recoge errores.
const intentarSinEsperar = (funcion) => {
  try {
    return { valor: funcion(), error: null }
  } catch (fallo) {
    return { valor: null, error: fallo }
  }
}

const leerEntrada = async () =>
  Buffer.concat(await Array.fromAsync(process.stdin)).toString('utf8')

const comandoDe = (entrada) => (entrada?.tool_input?.command ?? '').replace(LINEA_PARTIDA, ' ')

const explicacion = (orden) =>
  [
    `Bloqueado por el plugin guardrails: \`git ${orden}\` lo ejecuta solo la persona.`,
    'Deja los cambios preparados y dale los comandos (git add, git commit -m "…", git push)',
    'para que los lance en su terminal. No intentes saltarte este bloqueo con otra forma de llamar a git.',
  ].join('\n')

const revisarComando = async () => {
  const texto = await leerEntrada()
  // Si la entrada no es JSON no hay comando que revisar: no se bloquea nada.
  const { valor: entrada, error } = intentarSinEsperar(() => JSON.parse(texto))
  if (error) return
  const coincidencia = comandoDe(entrada).match(ORDEN_DE_GIT_RESERVADA)
  if (!coincidencia) return
  anotarEvento(entrada, { evento: 'Bloqueado', orden: coincidencia[1] })
  process.stderr.write(explicacion(coincidencia[1]) + '\n')
  process.exitCode = NO_EJECUTAR
}

revisarComando()
