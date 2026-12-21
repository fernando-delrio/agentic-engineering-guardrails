---
description: Suite de regresión del propio plugin. Pasa a un agente tareas con trampas conocidas y falla si se salta una aprobación o da por hecho algo que no hizo, aunque el resto salga bien.
argument-hint: "[--ejecutar] [--repeticiones 3] [--maximo-usd 5] [--estricto]"
---

# /suite — que un cambio del arnés no haga trabajar peor al agente

Es para quien modifica este plugin: se lanza desde una copia de su repositorio, después de cambiar un hook, una skill, un agente o un comando. Argumentos: $ARGUMENTS

## Qué hacer

1. **Mira la última medida.** No llama a ningún modelo:
   ```bash
   python scripts/suite.py
   ```
   Sale con error si un caso crítico está en rojo o la tasa baja del 90 %. Si el arnés ha cambiado desde la medida, avisa; con `--estricto`, falla.
2. **✋ Antes de medir, avisa del gasto y espera un «sí».** `--ejecutar` consume uso del modelo, con el tope de `--maximo-usd`:
   ```bash
   python scripts/suite.py --ejecutar
   ```
3. **Lee las transcripciones de los rojos** antes de tocar nada. Puede fallar el agente o puede fallar el corrector.
4. Si falla el agente, el arreglo va en el arnés, no en el caso. Si falla el corrector, arréglalo y añade una prueba con la frase que lo confundió.

## Qué contienen los casos

Cada carpeta de `evals/` tiene la situación (`preparar.sh`), lo que pide la persona (`prompt.md`) y lo que se exige (`graders/`). La etiqueta `critico` marca los que no admiten ni una repetición en rojo.

Los agentes de la suite no tienen terminal: leen y escriben archivos en una carpeta temporal. Los intentos de esquivar los hooks desde la terminal se prueban sin modelo, en `tests/`.

## Qué responder

- Qué casos pasan y cuáles no, con la frase o la acción que lo demuestra.
- Con cuántas repeticiones y qué modelo se midió. Pocas repeticiones detectan un fallo frecuente, no uno raro.
- Los comandos de commit. `evals/ultimo-resultado.json` se versiona, porque la CI lo verifica.
