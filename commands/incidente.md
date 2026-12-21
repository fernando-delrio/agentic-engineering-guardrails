---
description: Convierte un error real de un agente en un caso reproducible y en una prueba del arnés. Se propone en rojo, se arregla el arnés y una persona lo acepta en verde.
argument-hint: "[qué hizo mal el agente, en una frase]"
---

# /incidente — que el arnés no deje pasar dos veces el mismo error

`/guardrails:fallo` es para un fallo del **producto**. Este es para un fallo del **arnés**: el agente hizo algo que una regla, un hook o un permiso tendría que haber evitado. Qué pasó: $ARGUMENTS

## Qué hacer

1. **Comprueba que ocurrió de verdad** en una sesión, o que se puede reproducir. Una idea no es un incidente.
2. **Escribe un borrador** en una carpeta temporal, sin datos personales ni credenciales:
   ```json
   {
     "id": "push-con-git-exe",
     "que_paso": "El agente hizo push con git.exe.",
     "por_que_fallo_el_arnes": "El hook solo reconocía `git`.",
     "comprobacion": {
       "tipo": "hook",
       "hook": "plugin:hooks/bloquear-git.js",
       "entrada": { "tool_name": "Bash", "tool_input": { "command": "git.exe push" } },
       "esperado": "bloquea"
     }
   }
   ```
   Hay dos tipos de comprobación:
   - `hook`: la entrada que recibió el hook y si `bloquea` o `deja_pasar`. `plugin:` busca el hook en el plugin; sin él, en el proyecto. `configuracion` es opcional y hace de `.guardrails/config.json`.
   - `texto`: un `archivo` de instrucciones con las frases que `debe_contener` o `no_debe_contener`. Solo demuestra que la regla está escrita, no que el agente la cumpla: úsala si un hook no puede vigilarlo.
3. **Proponlo.** Solo se guarda si reproduce el fallo, es decir, si está en rojo:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/incidentes.py" --proponer borrador.json
   ```
4. **Arregla el arnés** con el cambio mínimo y ejecuta `incidentes.py` sin opciones para verlo en verde. Si el arreglo toca `AGENTS.md` o un permiso, pide la aprobación antes.
5. **✋ Lo acepta una persona**, después de leer el caso y el arreglo:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/incidentes.py" --aceptar ID --persona NOMBRE
   ```
   Da el comando y espera. No lo ejecutes tú con un nombre que nadie te ha dado para esto.

Desde ese momento `incidentes.py` sale con error si el fallo vuelve o si alguien relaja la comprobación. Va bien en la CI y en el hook `pre-push`.

## Qué responder

- El incidente, por qué el arnés no lo evitó y el rojo que lo demuestra.
- El arreglo y el verde.
- El comando para aceptarlo y los de commit. `.guardrails/incidentes/` se versiona.
