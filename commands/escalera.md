---
description: Muestra en qué escalón está cada regla de AGENTS.md (prosa, documentada o mecánica) y propone cuáles subir a una comprobación y cuáles recortar.
argument-hint: "[ruta del repositorio] [--json]"
---

# /escalera — qué reglas se cumplen solas y cuáles dependen de que alguien las lea

Una regla escrita en `AGENTS.md` solo se cumple si el agente la lee y la obedece. Una regla con prueba, linter, hook o CI se cumple aunque nadie la lea. Este comando mide en qué escalón está cada una. Argumentos: $ARGUMENTS

## Qué hacer

1. Ejecuta el script del plugin sobre el repositorio:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/escalera.py" $ARGUMENTS
   ```
   Si `CLAUDE_PLUGIN_ROOT` no está definida, usa `scripts/escalera.py` dentro de la carpeta del plugin.
2. Lee el informe. Es informativo: nunca falla y no cambia nada.
3. No edites `AGENTS.md` por tu cuenta. Es regla del proyecto y la aprueba una persona.

## Los tres escalones

- **Mecánica:** la regla cita una prueba, un hook, la CI o un linter, o dice que otra herramienta la hace cumplir.
- **Documentada:** la regla remite a un documento (`docs/`, `specs/`), pero nada la comprueba.
- **Prosa:** no cita nada.

## Qué proponer

- **Candidatas a subir:** reglas en prosa con una palabra absoluta («nunca», «siempre», «no», «solo»). Son las que una prueba, un linter o un hook pueden vigilar. Para cada una, di qué comprobación la cubriría y qué fallo real la originó, si consta en `ERRORES_APRENDIDOS.md`.
- **Candidatas a recortar:** reglas que ya tienen comprobación mecánica y siguen ocupando mucho texto. Se acortan a una línea que remita a la comprobación, para que `AGENTS.md` siga siendo un mapa corto.

## Cuidado

El escalón sale de lo que la regla **cita**, no de leer el código. Una regla puede estar vigilada por un hook o por una regla `deny` y aparecer como prosa si no lo nombra. Antes de proponer subir una regla, comprueba que no esté ya cubierta.
