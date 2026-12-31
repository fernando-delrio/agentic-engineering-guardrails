---
description: Ejecuta las pruebas que citan los fallos aprendidos y exige que pasen; con --romper reintroduce el fallo (campo Rompe) y exige que la prueba lo detecte.
argument-hint: "[ruta del repositorio] [--romper]"
---

# /comprobar — que la comprobación de un fallo funcione de verdad

`/guardrails:auditar` mira que la prueba citada **exista**. Este comando mira que **se ejecute y proteja**. Argumentos: $ARGUMENTS

## Qué hacer

1. Ejecuta el comprobador del plugin sobre el repositorio:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/comprobar.py" $ARGUMENTS
   ```
   Si `CLAUDE_PLUGIN_ROOT` no está definida, usa `scripts/comprobar.py` dentro de la carpeta del plugin. Para copiarlo a un proyecto hacen falta `scripts/comprobar.py`, `scripts/auditar.py`, `scripts/eventos.py`, `scripts/sin_lanzar.py` y `hooks/evento.schema.json`, en esas mismas carpetas.
2. **Nivel 1 (siempre):** cada prueba citada en `Comprobación:` se ejecuta con la orden de `.guardrails/config.json` (clave `ejecutar`, por extensión: `py`, `ts`, `js`). Tiene que pasar. **Saltada no es pasar:** si la prueba citada se salta o no se ejecuta ninguna, falla. Si dentro de un archivo solo se salta alguna, avisa. Se reconocen los resúmenes de pytest, unittest, `node --test`, Vitest, Jest y Playwright; con otra herramienta solo cuenta el código de salida.
3. **Nivel 2 (`--romper`):** para las entradas con campo `Rompe:`, el comprobador cambia el texto indicado, ejecuta la prueba y **la prueba tiene que fallar**. Restaura el archivo siempre. Úsalo con el árbol de trabajo guardado: no lo lances mientras editas ese archivo.
4. No corrijas nada por tu cuenta. Explica el informe.

## El campo `Rompe:`

Una línea, con tres textos entre comillas inversas, justo después de `Comprobación:`:

```markdown
**Comprobación:** `tests/test_limitador.py::test_el_limite_bloquea`
**Rompe:** en `app/limitador.py` cambiar `if intentos >= LIMITE:` por `if intentos >= 10**9:`
```

Es el cambio **mínimo** que reintroduce el fallo. Antes de romper nada se ejecuta la prueba tal cual: si ya falla (falta `pytest`, error de importación), sale `no_pasa_sin_romper`, porque ese fallo no demuestra que proteja. Si el texto ya no existe, el comprobador lo marca `obsoleto`: hay que actualizarlo.

Que la prueba falle no basta: tiene que fallar **por ese fallo**. Por eso el informe enseña el motivo. Otros dos resultados que no demuestran nada:

- `saltada`: sin romper nada, la prueba no llega a comprobar nada.
- `falla_por_otra_cosa`: tras romper, no arrancó la aplicación o el navegador, o la prueba ni se cargó. Fallaría con cualquier rotura.

## Qué responder

- Cuántas pruebas se ejecutaron y pasan, y cuáles no son ejecutables (reglas de lint, pasos de CI o sin orden configurada).
- Las que **no protegen solas**: pasan, pero nadie las lanza antes de publicar. El fallo podría volver sin que nada avise.
- Las saltadas, con su motivo si está en la prueba. Si se salta a propósito (por ejemplo, solo corre en Windows), dilo: en este equipo no protege, y hay que citar otra o comprobarla donde sí corre. No quites el salto por tu cuenta.
- Con `--romper`: cuántas entradas detectan el fallo, cuáles **no lo detectan** (la comprobación no protege nada), si el motivo que sale es el del fallo original y cuáles no tienen `Rompe:`.
- Lo más urgente, sin aplicarlo. Si la corrección cambia reglas del proyecto, pide aprobación antes.
