---
description: Mejora el propio arnés con pruebas. Junta las señales (auditor, incidentes abiertos, fallos pendientes, bloqueos repetidos, errores repetidos en las transcripciones, pruebas sin demostrar y reglas en prosa), propone una mejora, espera la aprobación de una persona y solo la conserva si la medida lo respalda.
argument-hint: "[ruta del repositorio]"
---

# /mejorar — que el arnés aprenda de lo que falla

El arnés no se cambia solo: detecta, propone y mide solo. Decide una persona. Argumentos: $ARGUMENTS

## Qué hacer

1. **Lista las mejoras**, de más a menos urgente:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/mejorar.py" $ARGUMENTS
   ```
   Si `CLAUDE_PLUGIN_ROOT` no está definida, usa `scripts/mejorar.py` dentro de la carpeta del plugin.
2. **Propón una sola.** Di qué señal la origina, qué archivo cambiarías, qué prueba lo demostraría y qué podría empeorar. Si ya se intentó y no se conservó, explica qué harías distinto.
3. **✋ Espera un «sí» expreso.** Con él, guarda la medida de partida con el nombre de quien aprueba:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/mejorar.py" --empezar ID --persona NOMBRE
   ```
   Nunca pongas un nombre sin que esa persona lo haya aprobado en esta conversación.
4. **Haz el cambio mínimo**, con la prueba primero y vista fallar. No leas los casos de `evals/` con la etiqueta `retenido`: sirven para comprobar que la mejora vale también en lo que no se vio.
5. **Mide:**
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/mejorar.py" --cerrar
   ```
   - **Se conserva:** la señal ha desaparecido y nada ha empeorado. Si el cambio toca este plugin, pasa además `/suite`: la parte retenida no puede bajar.
   - **Sigue abierta:** dice qué falta. Una mejora por bloqueos o por trazas necesita tres sesiones nuevas sin que se repita.
   - **No se conserva:** algo ha empeorado. Enseña el cambio que hay que deshacer y queda anotado para no repetirlo.
6. Si la persona dice que no, descártala con su motivo: `--descartar ID --persona NOMBRE --motivo "…"`. No se vuelve a proponer.

## Lo que no vale

Borrar la regla, borrar el fallo del registro o declararlo «no automatizable» hace desaparecer la señal, pero no es una mejora: `--cerrar` exige que suba la cifra que corresponde. No edites `.guardrails/mejoras.jsonl` a mano ni relajes una prueba para cerrar.

## Qué responder

- La mejora propuesta y su señal, o el resultado de medirla.
- Las cifras de antes y de después.
- Los comandos de commit para que los lance la persona. `.guardrails/mejoras.jsonl` se versiona: es la memoria de lo aprendido. `.guardrails/eventos.jsonl` no.
