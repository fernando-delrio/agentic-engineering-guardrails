// Hook del plugin guardrails que apunta entradas, salidas y llamadas a herramientas de los agentes.
// Nunca bloquea nada: si no puede leer la entrada o escribir el apunte, deja seguir.
const { anotarEvento, intentarSinEsperar } = require('./eventos.cjs')

const leerEntrada = async () =>
  Buffer.concat(await Array.fromAsync(process.stdin)).toString('utf8')

const registrar = async () => {
  const texto = await leerEntrada()
  const { valor: entrada, error } = intentarSinEsperar(() => JSON.parse(texto))
  if (error) return
  anotarEvento(entrada)
}

registrar()
