---
description: Registra un fallo real en ERRORES_APRENDIDOS.md y no lo da por cerrado hasta que tenga su Comprobación (prueba, regla o paso de CI que existe, o el motivo de por qué no se puede automatizar).
argument-hint: "[qué falló, en una frase]"
---

# /fallo — que un fallo no se cierre sin comprobación

Un fallo arreglado sin comprobación sigue abierto. Qué falló: $ARGUMENTS

## Qué hacer

1. **Comprueba que es un fallo real**, de verdad ocurrido. Una idea, un riesgo o una tarea pendiente no van en `ERRORES_APRENDIDOS.md`.
2. **Escribe la entrada arriba del todo** de la sección «Entradas», con la forma de la plantilla del proyecto:
   - título `## DD/MM/AAAA — qué falló, en una frase`;
   - `❌ Error:` qué pasó y cómo se vio;
   - `✅ Corrección:` qué se cambió, con la fecha;
   - `🎓 Concepto aprendido:` la regla que sirve para otros casos.
3. **Busca la comprobación antes de escribir el campo.** Mira si ya hay una prueba, una regla de lint o un paso de CI que habría saltado. Si no existe, escribe primero la prueba y comprueba que **falla** sin el arreglo.
4. **Rellena `Comprobación:`** con una sola de estas tres formas:
   - rutas reales entre comillas inversas, con `archivo::prueba` si se quiere precisar;
   - `no automatizable — <motivo de al menos una frase>`;
   - `pendiente`, solo si se sabe qué prueba falta y todavía no está escrita.
5. **Añade `Rompe:` si se puede:** el cambio mínimo, en una línea, que reintroduce el fallo (`en `archivo` cambiar `texto` por `texto roto``). Así `/guardrails:comprobar --romper` demuestra que la prueba lo detecta.
6. **Mide:** ejecuta `/guardrails:auditar` y di cuántos fallos hay ya con comprobación. `pendiente` y `no automatizable` no cuentan como cubiertos.

## Qué responder

- La entrada escrita, tal como queda.
- Qué prueba o regla la cubre y si la has visto fallar sin el arreglo, o `pendiente` con lo que falta.
- La cifra del auditor antes y después.
- No ejecutes ningún comando de Git: da a la persona los de commit para que los lance en su terminal.
