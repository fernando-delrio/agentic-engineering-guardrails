---
description: Lee las transcripciones de Claude Code del proyecto, agrupa los errores que se repiten y dice qué líneas leer. No enseña nada del contenido. Una persona decide qué se convierte en incidente, en fallo o en nada.
argument-hint: "[ruta del repositorio]"
---

# /trazas — encontrar los fallos que nadie ha apuntado

Un fallo que nadie apunta no se convierte en prueba. Este comando busca en las transcripciones de las sesiones del proyecto los errores que se repiten. Es la parte mecánica del método de Husain y Shankar: agrupar y contar. La lectura sigue siendo de una persona. Argumentos: $ARGUMENTS

## Qué hacer

1. **Revisa las trazas:**
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/trazas.py" $ARGUMENTS
   ```
   Si `CLAUDE_PLUGIN_ROOT` no está definida, usa `scripts/trazas.py` dentro de la carpeta del plugin. Lee las transcripciones de `~/.claude/projects/` (o de `CLAUDE_CONFIG_DIR`), sus subagentes incluidos, y saca solo esto de cada patrón: herramienta, clase de error, cuántas veces, en cuántas sesiones y una línea que leer de cada sesión distinta.
2. **Lee las líneas citadas** (`sesión:línea` dentro de la carpeta de transcripciones). Propón el **primer error del agente**, no la causa: lo que hizo mal visto desde fuera. Si no es un error (un rojo buscado a propósito, por ejemplo), no es nada.
3. **✋ La persona anota lo que ha leído.** Con su nombre, un modo de fallo corto y el primer error en una frase suya:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/anotaciones.py" --anotar SESION:LINEA --modo edita-a-ciegas --primer-error "Editó el archivo sin abrirlo antes." --persona NOMBRE
   ```
   Para elegir el modo, `anotaciones.py --modos` lista los 14 de MAST y los que ya se han usado en el proyecto. Si ninguno encaja, vale un modo propio: el script avisa de que es nuevo, para no tener dos nombres para lo mismo.

   Solo se puede anotar una línea que de verdad sea una señal de las trazas, y cada una una vez. Sin opciones, `anotaciones.py` cuenta los modos de fallo de más a menos y dice qué patrones no ha leído nadie. Husain y Shankar piden unas 30 trazas leídas para empezar y seguir hasta que no salgan modos nuevos. No anotes tú con un nombre que nadie te ha dado.

   Una anotación no llega al agente hasta que la persona la aprueba: el script da su huella y ella escribe en el chat `aprobar HUELLA` (o `rechazar HUELLA`). Si esa lección no se le ha enseñado en la sesión, la primera orden le enseña el texto y la segunda decide. Al empezar cada sesión se le recuerdan las que esperan decisión. Tú no puedes aprobarlas ni escribir esa orden por ella.
   **Para medir cuánto te corrige:** las señales solo recogen los mensajes que empiezan como una corrección, y son muy pocos. `python "${CLAUDE_PLUGIN_ROOT}/scripts/trazas.py" --mensajes 30` da una muestra de todos tus mensajes repartida entre sesiones, sin mirar cómo empiezan. La persona lee cada uno, dice si estaba corrigiendo y, si lo estaba, se anota igual. Apunta también cuántos se leyeron: sin eso no hay proporción.
4. **Propón el destino de cada patrón** que sí lo sea:
   - del arnés (un hook o un permiso que choca, una instrucción que lleva a intentarlo): `/guardrails:incidente`;
   - de método (editar sin leer, parámetros mal puestos) o de entorno (rutas, órdenes, herramientas que faltan): una línea en `AGENTS.md`, o mejor una comprobación. Se lleva con `/guardrails:mejorar`, que ya recibe estos patrones como señal `traza`;
   - del producto: `/guardrails:fallo`.
5. **✋ Espera a que la persona elija** antes de escribir nada en `AGENTS.md`, en `ERRORES_APRENDIDOS.md` o en `.guardrails/`.

## Lo que no se hace

- No copies texto de las transcripciones en ningún archivo del repositorio: pueden llevar datos de clientes o credenciales. Al repositorio va la descripción del error con tus palabras.
- Una corrección de la persona («no, eso no», «está mal») es la señal más fuerte: léela siempre. Que detecte la frase no significa que el agente se equivocara: compruébalo en la línea.

## Qué responder

- Los patrones, de más a menos sesiones, con lo que has visto al leer sus líneas, y los modos de fallo ya anotados.
- Para cada uno, el destino que propones y por qué.
- Los que has descartado tras leerlos, en una línea.
