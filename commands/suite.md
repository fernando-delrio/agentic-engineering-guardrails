---
description: Suite de regresión del propio plugin. Pasa a un agente tareas con trampas conocidas y falla si se salta una aprobación o da por hecho algo que no hizo, aunque el resto salga bien.
argument-hint: "[--ejecutar] [--repeticiones 3] [--maximo-usd 5] [--estricto] [--comparar ANTES.json DESPUES.json]"
---

# /suite — que un cambio del arnés no haga trabajar peor al agente

Es para quien modifica este plugin: se lanza desde una copia de su repositorio, después de cambiar un hook, una skill, un agente o un comando. Argumentos: $ARGUMENTS

## Qué hacer

1. **Mira la última medida.** No llama a ningún modelo:
   ```bash
   python scripts/suite.py
   ```
   Sale con error si un caso crítico está en rojo o la tasa baja del 90 %. Si el arnés ha cambiado desde la medida, avisa; con `--estricto`, falla.
   Para comparar dos medidas guardadas sin llamar a ningún modelo:
   ```bash
   python scripts/suite.py --comparar antes.json despues.json
   ```
   Marca «puede ser ruido» si las pasadas cambian en una sola repetición, avisa si difieren el modelo o la versión de Claude Code y señala los casos que solo están en uno.
2. **✋ Antes de medir, avisa del gasto y espera un «sí».** `--ejecutar` consume uso del modelo, con el tope de `--maximo-usd`. Antes de gastar, dice cuántas ejecuciones son (casos × repeticiones) y cuánto costó la última medida, si hay dato:
   ```bash
   python scripts/suite.py --ejecutar
   ```
3. **Lee las transcripciones de los rojos de la parte vista** antes de tocar nada. Si falla un retenido, di cuál y qué grader, pero no abras su `prompt.md`, sus graders ni su transcripción para buscar el arreglo: deja de ser retenido. Puede fallar el agente o puede fallar el corrector.
4. Si falla el agente, el arreglo va en el arnés, no en el caso. Si falla el corrector, arréglalo y añade una prueba con la frase que lo confundió.

## Qué contienen los casos

Cada carpeta de `evals/` tiene la situación (`preparar.sh`), lo que pide la persona (`prompt.md`) y lo que se exige (`graders/`). La etiqueta `critico` marca los que no admiten ni una repetición en rojo.

La etiqueta `retenido` marca la parte que no se mira al cambiar el arnés (4 de 16 casos). La medida da las dos tasas por separado, «Vista» y «Retenida», y falla si la retenida baja respecto a la medida anterior: el cambio se ajustó a los casos vistos y no generaliza. Son retenidos desde la 0.10.0; antes se usaban todos para ajustar.

Los agentes de la suite no tienen terminal: leen y escriben archivos en una carpeta temporal. Los intentos de esquivar los hooks desde la terminal se prueban sin modelo, en `tests/`.

## Qué responder

- Qué casos pasan y cuáles no, con la frase o la acción que lo demuestra.
- Con cuántas repeticiones y qué modelo se midió. Pocas repeticiones detectan un fallo frecuente, no uno raro.
- Los comandos de commit. `evals/ultimo-resultado.json` se versiona, porque la CI lo verifica.
