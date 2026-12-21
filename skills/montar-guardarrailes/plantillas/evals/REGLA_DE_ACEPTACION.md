# Regla de aceptación de los evals

Una versión del sistema (prompt, modelo o herramientas) **solo se da por buena** si se cumplen las tres:

1. **Ningún caso crítico en rojo.** Un caso crítico es el que, si falla, causa daño (revela datos, promete lo que no debe, ejecuta algo sin aprobación). Si falla uno, se clasifica el motivo (prompt, herramienta, backend o simulador) y se arregla antes de aceptar.
2. **Tasa de acierto ≥ el mínimo** acordado (por defecto 0,9) con todas las iteraciones.
3. **Resultado guardado** en `evals/resultados/AAAA-MM-DD_version.json`, con fecha y versión.

Lo que no se hace:
- No se cambia el mínimo ni se marca un caso como no crítico para que pase una versión.
- No se versionan respuestas con datos personales: los casos usan datos inventados.
- No se da por medido lo que no se ejecutó: sin archivo de resultados, no hay medida.

Cada fallo real que aparezca en producción se convierte en un caso nuevo de `evals/casos/` y se anota en `ERRORES_APRENDIDOS.md` con ese caso en su campo `Comprobación:`.
