# Errores aprendidos

Solo recoge fallos que ocurrieron de verdad. Cada entrada explica el arreglo, la regla reutilizable y **la comprobación automática que impide que vuelva**. Sin comprobación, el fallo sigue abierto.

## Cómo se escribe una entrada

```markdown
## DD/MM/AAAA — Qué falló, en una frase

❌ **Error:** qué pasó y cómo se vio.

✅ **Corrección (DD/MM/AAAA):** qué se cambió.

🎓 **Concepto aprendido:** la regla que se puede aplicar a otros casos.

**Comprobación:** `ruta/de/la/prueba.py::nombre_de_la_prueba`
**Rompe:** en `ruta/del/codigo.py` cambiar `texto del arreglo` por `texto que reintroduce el fallo`
```

`Rompe:` es opcional y es el nivel más fuerte: `/guardrails:comprobar --romper` cambia ese texto, ejecuta la prueba y exige que **falle**. Si la prueba pasa con el fallo reintroducido, no protege nada.

El campo `Comprobación:` es obligatorio y solo admite tres formas:

| Forma | Cuándo | Cuenta como cubierta |
|---|---|---|
| Una o más rutas entre comillas inversas a una prueba, una regla de lint o un paso de CI que existen | El fallo se puede vigilar sin una persona | Sí |
| `no automatizable — <motivo de al menos una frase>` | Depende de un entorno, de un PC o de una decisión humana | No: queda como deuda visible con su porqué |
| `pendiente` | Se sabe qué prueba falta y aún no está escrita | No: es deuda |

`/guardrails:auditar` y la prueba `test_errores_con_comprobacion.py` fallan si falta el campo o si una ruta citada no existe. El informe separa las cuatro cifras para que «no automatizable» y «pendiente» no maquillen el resultado.

## Entradas

(La más reciente, arriba.)
