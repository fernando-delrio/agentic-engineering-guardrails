---
description: Antes de irse de un ordenador, actualiza MEMORY.md y el plan, resume la sesión y da a la persona los comandos de commit y push (no los ejecuta).
disable-model-invocation: true
argument-hint: "[nota opcional sobre cómo se queda]"
---

# /cierre — dejarlo todo listo para seguir en otro sitio

La persona se va de este ordenador. **Lo que no esté en GitHub no estará en el otro.** Nota que añade: $ARGUMENTS

## Qué hacer

1. **Revisa qué ha cambiado:** `git status --short`, `git diff --stat` y, si la rama no existe en el remoto, dilo.
2. **Comprueba que no se sube nada roto:** pasa las pruebas, el lint y el formato que afecten a lo cambiado (los comandos están en `AGENTS.md`). Si algo falla, dilo claramente y pregunta si se sube igual a una rama de trabajo o se arregla antes.
3. **Actualiza `MEMORY.md`** (50 líneas como máximo; si no existe, créalo con la plantilla de la skill `montar-guardarrailes`):
   - estado actual en 3–5 líneas;
   - decisiones de hoy, con su porqué (las importantes van también a la bitácora si el proyecto tiene una);
   - el **siguiente paso concreto**, con el archivo;
   - lo que queda bloqueado y de quién depende.

   Lo que se haya convertido en regla fija se mueve a `AGENTS.md` y se quita de `MEMORY.md`.
4. **Marca en el plan** lo hecho y lo comprobado hoy, con `[x]` y la fecha (DD/MM/AAAA). Si solo está programado y no probado, dilo en la línea.
5. **Revisa que no se suba nada que no debe:** ni `.env`, ni credenciales, ni datos personales, ni archivos grandes generados.
6. **Cada fallo de hoy, una comprobación:** si en la sesión se arregló un fallo real, apúntalo en `ERRORES_APRENDIDOS.md` con su campo `Comprobación:` (la prueba, regla o paso de CI que impide que vuelva; si aún no existe, `pendiente`; si no se puede, `no automatizable — <motivo>`). Un fallo arreglado sin comprobación se da por abierto.
7. **Puerta de comprensión:** si el trabajo acaba en un pull request, propón `/guardrails:entrega`, que hace las preguntas según el riesgo. Si no, la persona debe poder contarlo en dos frases sin abrir el chat y decir qué prueba fallaría si estuviera mal. Si no puede, se simplifica o se descarta lo que no entiende.
8. **Mide:** ejecuta `/guardrails:auditar` con `--guardar` y di si ha empeorado algún control respecto a la última medición guardada en `.guardrails/historial.jsonl`.
9. **Lo que ha costado:** `python "${CLAUDE_PLUGIN_ROOT}/scripts/panel.py" --resumen` da por sesión la duración, los subagentes, los bloqueos, las aprobaciones, los tokens y el coste que estima Claude Code. Copia la línea de esta sesión tal cual. Si no hay ninguna, di que los hooks no han apuntado nada; no calcules otra cifra.

## Qué responder

1. **Resumen de la sesión:** qué se hizo, qué se comprobó, qué queda y lo que costó (paso 9). Con una suscripción, el coste estimado no es la factura.
2. **Los comandos para que los ejecute la persona** (nunca los ejecutas tú), con los archivos concretos o `-A` si todo debe ir:
   ```bash
   git add …
   git commit -m "tipo: mensaje en castellano"
   git push -u origin <rama>
   ```
   Si hace falta abrir un PR, dilo y di hacia qué rama.
3. Recordatorio final: «Comprueba en GitHub que el último commit está subido antes de irte».
