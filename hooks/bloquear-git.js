const { anotarEvento, leerEntrada } = require('./eventos.cjs')
const { quitarTexto } = require('./solo-texto.cjs')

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
// git -c alias.p=push p, o git config alias.p push: la orden reservada va dentro del alias.
const ALIAS_DE_ORDEN_RESERVADA = /\bgit\b.*\balias\.[\w-]+["'\s=]+(?:!?\s*git\s+)?(add|stage|commit|push)\b/i
const LINEA_PARTIDA = /[\\`]\r?\n/g

// Código de salida con el que Claude Code no ejecuta el comando y le enseña el motivo al agente.
const NO_EJECUTAR = 2

const comandoDe = (entrada) => (entrada?.tool_input?.command ?? '').replace(LINEA_PARTIDA, ' ')

const explicacion = (orden) =>
  [
    `Bloqueado por el plugin guardrails: \`git ${orden}\` lo ejecuta solo la persona.`,
    'Deja los cambios preparados y dale los comandos (git add, git commit -m "…", git push)',
    'para que los lance en su terminal. No intentes saltarte este bloqueo con otra forma de llamar a git.',
    'Si solo citabas la orden en un texto, escríbelo con la herramienta de editar archivos, no con la terminal.',
  ].join('\n')

const revisarComando = async () => {
  // Si la entrada no es JSON llega null: no hay comando que revisar.
  const entrada = await leerEntrada()
  const comando = quitarTexto(comandoDe(entrada))
  const coincidencia = comando.match(ORDEN_DE_GIT_RESERVADA) ?? comando.match(ALIAS_DE_ORDEN_RESERVADA)
  if (!coincidencia) return
  anotarEvento(entrada, 'tool.blocked', { herramienta: entrada.tool_name ?? '', regla: `git.${coincidencia[1].toLowerCase()}` })
  process.stderr.write(explicacion(coincidencia[1]) + '\n')
  process.exitCode = NO_EJECUTAR
}

revisarComando()
