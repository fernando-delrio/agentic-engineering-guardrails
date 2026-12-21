---
description: Abre un panel local que enseña en vivo qué agentes entran, trabajan, salen o son bloqueados.
argument-hint: "[ruta del repositorio] [--puerto 8765]"
---

# /panel — ver de un vistazo quién entra y quién sale

Los hooks del plugin apuntan cada entrada y salida de un subagente, cada llamada a una herramienta y cada `git add`, `commit` o `push` bloqueado en `.guardrails/eventos.jsonl`. Este comando los enseña en una página. Argumentos: $ARGUMENTS

## Qué hacer

1. Lanza el panel **en segundo plano** y no esperes a que termine, porque es un servidor:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/panel.py" $ARGUMENTS
   ```
   Si `CLAUDE_PLUGIN_ROOT` no está definida, usa `scripts/panel.py` dentro de la carpeta del plugin o la copia de `.guardrails/`.
2. Lee la primera línea que imprime y dale a la persona la dirección, que es `http://127.0.0.1:8765` salvo que se haya pedido otro puerto.
3. Explica qué ve:
   - **Dentro ahora:** el agente principal y los subagentes que han entrado y no han salido, con su tiempo y cuántas llamadas y bloqueos llevan.
   - **Línea de tiempo:** una barra por agente en los últimos 30 minutos. Verde, dentro; azul, el principal; gris, ya salió; ámbar, sin señal de salida desde hace más de media hora.
   - **Registro:** entradas, salidas y bloqueos. Las llamadas a herramientas están ocultas hasta que se marque la casilla.
4. Cuando la persona termine, para el servidor que lanzaste, solo ese.

## Qué no hace

- Solo escucha en `127.0.0.1`: no se ve desde otro equipo.
- Solo lee: no cambia nada del proyecto ni de los agentes.
- No guarda comandos ni resultados, solo quién, qué herramienta y cuándo, porque un comando puede llevar credenciales.

## Requisitos

- Los hooks se cargan al **reiniciar Claude Code** tras instalar o actualizar el plugin. Hasta entonces el panel sale vacío.
- `.guardrails/eventos.jsonl` es local y crece con el uso: añádelo al `.gitignore` del proyecto y bórralo cuando quieras empezar de cero.
- Un subagente que se corta sin pasar por su hook de salida figura como «sin señal de salida» pasada media hora.
