# Estudio de futuro del plugin (21/12/2026)

Qué se le puede añadir a `guardrails` después de la 0.3.0, ordenado por lo que más reduce el riesgo real. Cada idea dice qué problema resuelve, cuánto cuesta y qué lo bloquea. Las ideas 1 a 4 ya están hechas (la 2, la 3 y la 4 en la 0.4.0; la 1 en la 0.5.0); el resto sigue sin hacer.

## Lo que ya se sabe que falta

La 0.3.0 comprueba que cada fallo aprendido **cita una prueba que existe**. No comprueba que **esa prueba falle si el fallo vuelve**. Es el hueco más serio: un fallo puede figurar como cubierto con una prueba que nunca lo habría detectado.

## Ideas, de más a menos urgente

| # | Idea | Problema que resuelve | Coste | Bloqueo |
|---|---|---|---|---|
| 1 | **Comprobación que se ejecuta.** *(Hecha en 0.5.0.)* `/guardrails:comprobar` corre cada prueba citada y exige que pase. Segundo nivel, con `--romper`: un campo `Rompe:` con el cambio mínimo que reintroduce el fallo; se aplica sobre el archivo real, se exige que la prueba falle y se restaura siempre al terminar | Una comprobación citada que no protege nada | Hecho. Queda por usar: ninguna entrada de la tienda lleva todavía `Rompe:` | Ninguno técnico. Para `--romper` hace falta un árbol limpio y nadie más editando |
| 2 | **Historial y tendencia.** `auditar --json` guarda una línea por ejecución en `.guardrails/historial.jsonl` y `/guardrails:cierre` enseña si mejora o empeora | Hoy cada auditoría es una foto; no se ve si la cobertura de fallos sube | Bajo | Ninguno |
| 3 | **El auditor en la CI.** Un paso de la plantilla de CI que ejecuta el script (solo biblioteca estándar) y falla si hay fallos | La medición solo corre si alguien se acuerda | Bajo | El script tiene que viajar con el proyecto o descargarse por versión |
| 4 | **`/guardrails:fallo`.** Un comando que crea la entrada de `ERRORES_APRENDIDOS.md` obligando a rellenar `Comprobación:` antes de cerrar | Hoy la entrada se escribe a mano y el campo se olvida | Bajo | Ninguno |
| 5 | **Auditar varios repositorios a la vez** (`auditar --todos`): la tienda, el plugin y los proyectos nuevos en una sola tabla | Con más de un proyecto, la deriva se ve en uno y no en los otros | Bajo | Ninguno |
| 6 | **Evals con juez de modelo opcional**, con tope de gasto y resultados en el formato ya definido | Hay criterios que una búsqueda de frases no puede juzgar | Medio | Tarjeta y tope de gasto en el proveedor |
| 7 | **Deriva entre el `CLAUDE.md` global y el del proyecto.** Aviso cuando el global repite reglas que ya cita el proyecto | La norma vive en tres sitios hoy | Bajo | El global es privado del usuario: el aviso solo lee |
| 8 | **Escalera de la regla.** *(Primera versión en 0.6.0: `/guardrails:escalera`.)* Cada regla de `AGENTS.md` nace como texto y debería subir a una prueba, un linter, un hook o la CI. El comando dice en qué escalón está cada una (prosa, documentada o mecánica), qué reglas en prosa son comprobables y cuáles ya están vigiladas y se pueden recortar a una línea. Así `AGENTS.md` sigue siendo un mapa corto, como pide OpenAI, y no acumula reglas que ya no hacen falta | Reglas que dependen de que el agente las lea y las obedezca, y un `AGENTS.md` que solo crece | Bajo la primera versión; medio si se quiere medir de verdad | La primera versión adivina el escalón por lo que la regla cita: no ve un hook ni un `deny` que no se nombre. Falta cruzarla con `.claude/settings.json` y con `ERRORES_APRENDIDOS.md` |
| 9 | **Revisión de trazas.** Un comando que lee las sesiones y el registro de llamadas, agrupa los fallos repetidos y propone entradas para `ERRORES_APRENDIDOS.md` ya con `Comprobación:`. Es el método de Husain aplicado al propio trabajo con agentes | Los fallos que nadie escribe no se convierten en prueba | Medio | Privacidad: las transcripciones pueden llevar datos de clientes. Hay que decidir qué se lee y dónde se queda |
| 10 | **Experimentos sobre el arnés.** Cada cambio en `AGENTS.md`, una skill o un hook se prueba contra un conjunto fijo de casos antes y después, y solo se acepta si no hay regresión crítica (la idea de Harness² aplicada a mano) | Hoy un cambio del arnés se cree bueno, no se mide | Alto | Evals ejecutándose de verdad: tarjeta y tope de gasto en el proveedor |

**Orden propuesto:** 4, 2 y 3 son baratas y se pueden hacer juntas en una 0.4.0. La 1 es la que más valor da y va en la 0.5.0 con su formato decidido. La 8 sigue (0.6.0 con su primera versión); después la 9. La 6 y la 10 esperan a la tarjeta.

## Rattle: qué opino

Rattle es un lenguaje de Anthropic parecido a Rust, con tipos dependientes, pensado para demostrar que el código cumple lo que se le exige. Se publicó el 17/12/2026 como **avance de investigación sin mantenimiento ni auditoría, no apto para producción** (según las noticias del lanzamiento; no lo he instalado ni leído su documentación).

**No lo usaría para escribir el plugin.**
- El auditor es un script de Python que lee archivos de texto. Su riesgo es el proceso (que una regla se quede atrás), no la seguridad de memoria ni la corrección a nivel de máquina, que es lo que Rattle demuestra.
- Añadiría una cadena de herramientas que instalar en cada PC, cuando hoy basta con Python y Node, que ya están.
- Anthropic desaconseja usarlo en producción y no promete mantenerlo.

**Sí lo usaría como experimento aparte**, fuera del plugin y sin distribuirlo: escribir en Rattle la regla de `aprobacion_humana.py` («una acción solo se ejecuta si una persona la aprobó, y una sola vez») y la regla de aceptación de los evals («ningún crítico en rojo y la tasa no baja»), y ver si se pueden demostrar. Son funciones puras y pequeñas, justo el tipo de cosa que ese lenguaje promete. Dos o tres días como máximo. Valor: aprender cómo se verifica código de un agente, que encaja con la ruta de AI engineer (spec 039), y una historia concreta para el CV. Si el experimento sale bien, se vuelve a hablar.

Fuentes: [AI Weekly](https://aiweekly.co/alerts/anthropic-releases-rattle-verified-rust-like-systems-language), [Runtime Wire](https://runtimewire.com/article/anthropic-makes-rust-like-rattle-public-as-an-unmaintained-research-preview), [Hackernoon](https://hackernoon.com/rattle-vs-rust-anthropics-new-programming-language-proves-code-correct-down-to-the-x86-bytes).
