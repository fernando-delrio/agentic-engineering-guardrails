---
description: Enseña la tarjeta de antes de subir - qué cambió, qué lo demuestra, qué no está comprobado y qué riesgo tiene. Sale de git y del registro de pruebas, no de lo que diga el agente. No cambia nada ni bloquea.
argument-hint: "[--json]"
---

# /tarjeta — lo justo para decidir antes de subir

Ejecuta desde la raíz del proyecto:

```bash
python "${CLAUDE_PLUGIN_ROOT}/scripts/tarjeta.py" $ARGUMENTS
```

**Pega la salida tal cual**, en un bloque de código. No la resumas, no la reescribas y no añadas valoraciones tuyas: la tarjeta existe para que la persona decida con datos y no con lo que opine quien ha hecho el cambio.

Si un aviso se puede resolver (por ejemplo, «ninguna prueba registrada»), dilo en una línea aparte y pregunta si lo haces. Las pruebas se registran cuando se ejecutan sin tubería ni `||` detrás.
