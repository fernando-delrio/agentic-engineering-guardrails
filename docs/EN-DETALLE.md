# Cada pieza en detalle

Lo que el [README](../README.md) resume: qué hace cada hook, comando y skill, cómo se usa a diario, cómo se mide y qué plantillas trae.

## Qué trae

| Pieza | Qué hace |
|---|---|
| **Hook `bloquear-git`** | Antes de cada comando de Bash o PowerShell, bloquea `git add`, `git commit` y `git push`, los lance el agente principal o un subagente, y le pide que dé los comandos a la persona. Reconoce las opciones globales, `git.exe`, las rutas con espacios y `git stage`. Bloquea también crear un alias que las esconda, pero no ve uno que ya existiera ni una orden dentro de un script: es una barrera contra descuidos, no un sandbox |
| **Hook `lecciones`** | Al empezar cada sesión, mete como contexto los tres modos de fallo que la persona más ha anotado en los últimos 30 días, cada uno con su última frase. Solo entra lo que la persona aprobó escribiendo `aprobar HUELLA` en el chat; la decisión se guarda fuera del repo y, si alguien cambia la lección, deja de valer. Lo que nadie ha aprobado se le enseña a la persona, nunca al agente. Lo viejo no entra: el contexto es escaso. Sin anotaciones no dice nada. Probado con una sesión real de Claude Code |
| **Hook `registrar-pruebas`** | Cuando un agente ejecuta las pruebas del proyecto, apunta si pasaron, fallaron o no probaron nada, sin guardar el comando ni la salida. Solo cuenta si las pruebas van las últimas y nada tapa el resultado. Los patrones por defecto cubren pytest, unittest, npm, pnpm, yarn, vitest, jest, go, cargo, dotnet, mvn y gradle; la clave `pruebas` de `.guardrails/config.json` los sustituye |
| **Hook `exigir-aprobacion`** | Bloquea las acciones de `acciones_sensibles` hasta que la persona aprueba esa llamada concreta. Apagado mientras el proyecto no defina ninguna |
| **Comando `/guardrails:arranque`** | Al llegar a un ordenador: rama, si hay que hacer `git pull`, lo último que se hizo y el siguiente paso (de `MEMORY.md`, el plan y la spec activa). No cambia nada |
| **Comando `/guardrails:cierre`** | Antes de irse: pasa las pruebas, actualiza `MEMORY.md` y el plan, resume la sesión con sus tokens y su coste estimado, y da los comandos de commit y push |
| **Comando `/guardrails:auditar`** | Mide si el arnés sigue al día con **dieciséis controles** (documentos base, una sola fuente de reglas, memoria, permisos, pre-push, tarjeta antes de subir, pruebas que nadie lanza, rutas citadas, órdenes citadas, mapa de specs, fallos con comprobación, evals, reglas repetidas y resultados de evals) y da un informe. Solo lee y no tiene dependencias. Sale con error si algo falla; los avisos no hacen fallar |
| **Comando `/guardrails:tarjeta`** | La tarjeta de antes de subir: qué cambió, qué lo demuestra, qué no está comprobado, si hay trampas para salir en verde, qué rutas de riesgo se tocan (clave `rutas_de_riesgo`) y cuántas veces te ha pedido algo el agente. La misma sale en el `pre-push`. No bloquea |
| **Comando `/guardrails:entrega`** | El mensaje del pull request con cada casilla unida a su prueba. Se publica solo el texto que apruebas, la casilla de la CI se marca y se desmarca sola, y la de las pruebas se desmarca si subes otro commit ([detalle](#la-entrega-casillas-que-no-pueden-mentir)) |
| **Comando `/guardrails:comprobar`** | Ejecuta las pruebas que citan los fallos aprendidos y exige que pasen. Con `--romper` reintroduce el fallo (campo `Rompe:`) y exige que la prueba lo detecte: así se sabe que protege, no solo que existe. Una prueba saltada no cuenta como que pasa, y una que falla porque no arranca el navegador o la aplicación, tampoco como que detecta |
| **Comando `/guardrails:escalera`** | Dice en qué escalón está cada regla de `AGENTS.md`: mecánica (la vigila una prueba, un hook, la CI o un linter), documentada (solo remite a un documento) o prosa. Propone qué reglas subir a una comprobación y cuáles recortar. En desarrollo: es una heurística |
| **Comando `/guardrails:panel`** | Abre en `127.0.0.1` una página que enseña en vivo qué agentes están dentro, cuáles han salido y qué se ha bloqueado, con una línea de tiempo por agente y una tabla de sesiones con sus tokens y su coste estimado. Arriba, «Lo que aprende»: cada error repetido con su estado (sin leer, anotado, en lección, en medida o aprendido) y las lecciones que entran en la próxima sesión. Lo alimentan los hooks del plugin con un [contrato cerrado](../hooks/EVENTOS.md): quién, qué herramienta y cuándo, nunca el comando. Los tokens son los que devolvió el proveedor y el coste, la estimación de Claude Code. En desarrollo |
| **Comando `/guardrails:limpieza`** | Una vez al mes: código sin uso, excepciones a las normas (`eslint-disable`, `noqa`…) con su antigüedad y si llevan motivo, y órdenes `npm run` citadas que ya no existen. Solo lee: la persona elige qué se quita |
| **Comando `/guardrails:mejorar`** | El ciclo de mejora del arnés: detecta señales, propone, espera la aprobación de una persona, mide antes y después y anota qué se conservó, qué no y qué se descartó. En desarrollo |
| **Comando `/guardrails:trazas`** | Lee las transcripciones de Claude Code del proyecto, subagentes incluidos, y agrupa los errores que se repiten: herramienta, clase de error de una lista cerrada, veces, sesiones y una línea que leer de cada sesión distinta. No enseña nada del contenido. La persona anota el primer error de las líneas que lee, con un modo propio o uno de los 14 de la taxonomía MAST (`--modos` los lista), y `anotaciones.py` cuenta los modos de fallo. Los patrones del arnés pasan a `/guardrails:mejorar` como señal, que recuerda si nadie los ha leído. En desarrollo |
| **Comando `/guardrails:incidente`** | Convierte un error real de un agente en una prueba del arnés: se propone en rojo, se arregla y lo acepta una persona en verde. En desarrollo |
| **Comando `/guardrails:suite`** | Para quien modifica el plugin: pasa a un agente 16 tareas con trampas y falla si un caso crítico se pone en rojo. Cuatro son retenidas: no se miran al cambiar el arnés y la medida falla si bajan, porque entonces el cambio no generaliza. Guarda coste, turnos y duración por caso, y `--comparar` compara dos medidas sin llamar a ningún modelo. Guarda en local las transcripciones de los rojos. En desarrollo |
| **Comando `/guardrails:fallo`** | Registra un fallo real en `ERRORES_APRENDIDOS.md` y no lo da por cerrado hasta que tenga su `Comprobación:`. Es la forma de que la capa de fallos a comprobaciones no dependa de acordarse |
| **Skill `flujo-sdd`** | El flujo Spec-Driven Development con subagentes y dos aprobaciones humanas: spec en EARS → revisión → ✋ → plan y tareas → ✋ → una tarea cada vez → validación RF por RF |
| **Agentes `planner`, `implementer` y `reviewer`** | Los subagentes de ese flujo. El planner solo escribe en `specs/`, el implementer hace una tarea y para, y el reviewer solo lee y da un VEREDICTO |
| **Skill `montar-guardarrailes`** | Monta el arnés en un proyecto: `AGENTS.md` corto como única fuente de reglas, `CLAUDE.md` que lo importa, `MEMORY.md` versionado, permisos, hook `pre-push`, pruebas de reglas de contenido, registro de fallos con comprobación, frescura del repositorio, evals y CI |

Plantillas, para copiar en cada proyecto:

| Carpeta | Archivos |
|---|---|
| [skills/montar-guardarrailes/plantillas/](../skills/montar-guardarrailes/plantillas/) | `AGENTS.md`, `CLAUDE.md`, `MEMORY.md`, `settings.json` (para `.claude/`), `pre-push` (para `.githooks/`), `test_reglas_de_contenido.py`, `ERRORES_APRENDIDOS.md` y `test_errores_con_comprobacion.py`, `test_frescura_del_repositorio.py`, `test_una_sola_norma.py`, `evals/` (ejecutor, casos y regla de aceptación), `registro_de_llamadas.schema.json` con su `registro_de_llamadas.py` y `aprobacion_humana.py`, cada uno con su prueba |
| [skills/flujo-sdd/plantillas/](../skills/flujo-sdd/plantillas/) | `spec.md` (EARS), `plan.md`, `tasks.md`, `CONSTITUCION.md` |

## Cómo se usa: montar, trabajar, medir

1. **Montar** (una vez por proyecto): `monta los guardarraíles`. La skill crea `AGENTS.md` corto, `CLAUDE.md`, `MEMORY.md`, permisos, hook `pre-push` y las pruebas de reglas.
2. **Trabajar** cada día: `/guardrails:arranque` al empezar y `/guardrails:cierre` al terminar. Para algo nuevo con lógica o datos, el flujo SDD con sus dos aprobaciones.
3. **Medir** cuando quieras: `/guardrails:auditar` da un informe con cifras, sin fiarse de la sensación. Con `--guardar` deja una línea en `.guardrails/historial.jsonl` y dice si el arnés mejora o empeora. En la CI corre sola con la plantilla `ci_auditoria.yml`.
4. **Comprobar que protege:** `/guardrails:comprobar` ejecuta las pruebas citadas y `--romper` exige que fallen al reintroducir el fallo.
5. **Registrar un fallo:** `/guardrails:fallo` escribe la entrada y exige su comprobación.
6. **Encontrar lo que nadie apuntó:** `/guardrails:trazas` agrupa los errores que se repiten en las sesiones y dice qué líneas leer.
7. **Mejorar el arnés:** `/guardrails:mejorar` propone el siguiente cambio y mide si vale.

## Cómo aprende

```text
señal → propuesta → ✋ aprobación → cambio con su prueba → medida → se conserva o se deshace
  ▲                                                                          │
  └──────────────── .guardrails/mejoras.jsonl recuerda el resultado ◄────────┘
```

Y desde las sesiones, sin que nadie apunte nada:

```text
transcripciones → /guardrails:trazas agrupa → ✋ la persona lee y anota el primer error
      ▲                                                       │
      │                       ✋ la persona aprueba la lección: «aprobar HUELLA»
      │                                    hook lecciones: entra en la siguiente sesión
      │                                                       │
      └──── /guardrails:mejorar mide si el error vuelve en tres sesiones nuevas ◄──┘
```

- **Las señales salen de datos, no de la opinión del modelo:** controles en aviso o fallo, incidentes sin cerrar, fallos pendientes, el mismo agente bloqueado tres veces o más, errores que se repiten en las transcripciones, pruebas que nadie ha visto fallar y reglas que solo viven en texto. Un error de las transcripciones se da por corregido solo tras tres sesiones nuevas sin que vuelva.
- **No se cambia solo.** El script no edita reglas ni código, y sin `--persona` no empieza nada.
- **Hacer trampa no cuenta.** Borrar la regla o el fallo del registro hace desaparecer la señal, pero la mejora solo se cierra si sube la cifra que le toca, y nunca si otra empeora.
- **Tiene memoria.** Lo descartado no se vuelve a proponer, y lo que se intentó sin éxito aparece con su motivo.

Mide el arnés, no la calidad de las respuestas del modelo: para eso hacen falta evals ejecutándose.

**Quién decide qué aprende el agente.** `.guardrails/anotaciones.jsonl` se versiona para que el equipo comparta lo aprendido, y por eso mismo lo puede escribir cualquiera con acceso al repo, o el propio agente. Una lección solo entra en el contexto si una persona la aprobó en el chat después de ver su texto, y esa decisión se guarda en `~/.claude/guardrails/`, fuera del repo. Cada persona del equipo aprueba en su máquina lo que su agente va a tener en cuenta.

El hook frena las vías directas, pero el agente se ejecuta con tu usuario: con un script retorcido podría escribir esa carpeta. La frontera de verdad son dos piezas de Claude Code:

- **El sandbox de Bash** (`/sandbox`): según la documentación de Claude Code, los comandos solo pueden escribir en la carpeta del proyecto y en una temporal, no en tu carpeta personal.
- **Reglas `deny` para las herramientas de archivos**, que no pasan por el sandbox. La plantilla de `settings.json` ya trae `Read(~/.claude/guardrails/**)` y `Edit(~/.claude/guardrails/**)`; la de `Edit` cubre también `Write`.

## Los momentos que importan

La persona participa siempre, en pocos momentos y con lo justo delante. Fuera de ellos, el agente no interrumpe.

| Momento | Qué ve | Quién decide |
|---|---|---|
| Antes de empezar | La spec y el plan (flujo SDD) | La persona aprueba |
| Antes de algo sin vuelta atrás | La acción exacta y cómo se deshace | `aprobar HUELLA` |
| Al aprender una lección | El texto de la lección | `aprobar HUELLA` |
| Antes de subir | La tarjeta | La persona: la tarjeta no bloquea |

## De un fallo real a una comprobación

La idea central: **un fallo arreglado sin comprobación sigue abierto.** Cada entrada de `ERRORES_APRENDIDOS.md` lleva un campo `Comprobación:` con la prueba, la regla de lint o el paso de CI que impide que vuelva. Hay tres formas válidas y solo la primera cuenta como cubierta:

1. Una ruta real a una prueba, regla o paso de CI, con `archivo::prueba` si se quiere precisar. La prueba `test_errores_con_comprobacion.py` falla si el archivo o el nombre ya no existen.
2. `no automatizable — <motivo>`: queda como deuda visible con su porqué.
3. `pendiente`: se sabe qué falta y aún no se ha escrito.

`/guardrails:auditar` cuenta las cuatro cifras por separado (con comprobación, no automatizable, pendiente y sin campo), para que lo no automatizable no maquille el resultado. Medido en un proyecto real: de 33 fallos, 25 con comprobación, 6 no automatizables y 2 pendientes.

## Aprobar una acción, no una herramienta

«Puede usar Bash» es un permiso demasiado ancho. En `.guardrails/config.json` dices qué acciones necesitan tu permiso ([ejemplo](../skills/montar-guardarrailes/plantillas/config.json)):

```json
{ "acciones_sensibles": [{ "nombre": "publicar-paquete", "patron": "\\bnpm\\s+publish\\b" }] }
```

```mermaid
sequenceDiagram
    participant A as Agente
    participant H as Hooks de guardrails
    actor T as Tú
    A->>H: npm publish
    H-->>T: acción pendiente, con su huella 73643857
    H-->>A: bloqueado hasta que la persona apruebe
    T->>H: aprobar 73643857
    A->>H: npm publish, la misma llamada
    H-->>A: pasa una vez
    A->>H: npm publish
    H-->>A: bloqueado otra vez, el permiso ya se gastó
```

Para negarla, escribe `rechazar 73643857`.

La huella cubre la sesión, la herramienta, sus parámetros, la carpeta y la rama. Si cambia algo o pasan 15 minutos, se vuelve a bloquear. El agente no puede escribir la aprobación, mandarse el mensaje que la concede ni quitar la regla.

**Hasta dónde llega:** reconoce el texto del comando, no lo que hace. Un agente que quiera esquivarlo puede esconder la orden en un script. Para un límite de verdad hace falta el sandbox y credenciales sin permiso.

## Límites de la sesión

Para lo que no es una regla del proyecto, sino de hoy: «esto no lo toques».

| Escribes en el chat | Qué pasa |
|---|---|
| `limite: no tocar tests/` | Cambiar algo de `tests/` pide tu aprobación, con la misma orden `aprobar HUELLA` |
| `limite ver` | Los límites de esta sesión, numerados |
| `limite quitar 1` | Quita ese límite |

Vale una carpeta, un archivo o un patrón (`*.env`), y varios a la vez (`tests/, docs y *.env`). Sin barra (`tests`, `*.env`) cuenta en cualquier carpeta; con barra (`src/legado`), desde la carpeta donde se abrió la sesión. Tiene que ser el mensaje entero: una frase que cite la orden no pone nada, y «no toques las pruebas» en lenguaje corriente tampoco. El límite es de la sesión: sobrevive a compactar y a retomarla, y una sesión nueva empieza sin él.

Se frena editar y escribir desde la terminal (redirigir, borrar, mover, copiar encima, `sed -i`, restaurar la ruta con git), y también borrar o restaurar una carpeta que la contenga (`git checkout .`, `git reset --hard`). Leer y ejecutar pruebas no se toca.

**Hasta dónde llega:** se miran las órdenes corrientes. Un script que escriba por dentro, o herramientas que reescriben archivos (un formateador, `find -delete`, `xargs rm`), no se ven antes de ejecutarlas. Por eso la tarjeta avisa de cualquier archivo limitado que haya cambiado después de poner el límite, en las últimas 24 horas. No es un sandbox.

## La entrega: casillas que no pueden mentir

Una casilla marcada en un pull request es una afirmación. `/guardrails:entrega` prepara el mensaje con la plantilla del proyecto y une cada una a quien puede demostrarla:

| Quién la demuestra | Cuándo se marca |
|---|---|
| El registro de pruebas («All tests pass») | La última vez pasaron todas y no ha cambiado nada después. Si subes otro commit, se desmarca |
| La CI («CI is green») | Han terminado bien todas las comprobaciones del último commit. Se anota el commit al lado |
| Tú (el resto) | Solo si la marcas tú. Ante la duda, o con dos afirmaciones en una, es tuya |

Tú apruebas el texto exacto, que el hook te enseña sacado del archivo y no de lo que cuente el agente. Esa aprobación incluye mantener al día dos casillas hasta que el PR se fusione. **Al subir otro commit se desmarcan las dos.** La de la CI vuelve a marcarse si pasa; la de las pruebas, cuando las ejecutes y vuelvas a usar `/guardrails:entrega`. Las tuyas no se tocan. El `pre-push` lo hace con su copia de `casilla_ci.py`: si es de otra versión, al publicar se avisa.

**Según el riesgo.** Solo documentación o imágenes: nada más. Código corriente: sin preguntas; junto al mensaje que apruebas van dos líneas con qué cambia y qué puede romperse. Accesos, pagos, migraciones, secretos, dependencias o CI: cuatro preguntas. Las rutas delicadas son las de la tarjeta (`rutas_de_riesgo`). Un equipo que esté aprendiendo puede pedir dos preguntas también en código corriente con `{ "entrega": { "preguntar_desde": "medio" } }`; las del riesgo alto no se pueden quitar.

**Si una casilla de tu proyecto no se reconoce**, dilo en `.guardrails/config.json` (`demuestra` puede ser `pruebas`, `ci` o `persona`):

```json
{ "entrega": { "casillas": [{ "contiene": "added or updated", "demuestra": "pruebas" }] } }
```

**Hasta dónde llega:** si subes sin el `pre-push` (desde la web u otro ordenador), la casilla no se entera hasta la siguiente subida o entrega. Después de cada subida se mira la CI durante 30 minutos, también con la casilla ya marcada, por si una comprobación llega tarde o se relanza; se corta si apagas el ordenador, y lo que cambie después no se ve. Con conflictos o con ejecuciones que esperan permiso no se marca. Que una casilla sea verdad dice que esa comprobación pasó en ese commit, no que el cambio sea bueno. El agente usa tu cuenta de GitHub: un script retorcido podría editar el PR por otro camino.

## La CI: que el verde signifique algo

La casilla «CI is green» vale lo que valga la CI. `montar-guardarrailes` deja una lista para Node o Python, con los trabajos en paralelo:

| Trabajo | Para si |
|---|---|
| Formato, Lint, Pruebas (dos versiones), Compilar, Navegador | Lo de siempre. Los dos últimos, solo si el proyecto los usa |
| Claves (`gitleaks`) | Los commits del cambio añaden algo con forma de clave. Enseña el archivo y la línea, nunca la clave |
| Librerías (`osv-scanner`) | El cambio añade una librería con un fallo conocido. Lo que ya había se cuenta y no para |
| Sin uso (`knip` o `vulture`) | **Nunca para, solo avisa en la tarjeta:** lo que deja de usarse por el cambio |
| **Listo** | Alguno de los que paran no ha pasado, se ha cancelado o se ha saltado |

En GitHub marcas como obligatorio **solo «Listo»**. Ese trabajo deja también la tarjeta en el resumen de la ejecución, para que quien revisa la vea sin instalar nada. Usa los scripts y las rutas delicadas de la rama de destino, no los que traiga el cambio, y no comenta en el PR: haría falta permiso de escritura.

**Cuándo se prueba cada cosa:** al hacer commit, formato y lint, en segundos; al subir a `main`, las comprobaciones del `pre-push`; en la CI, todo y en limpio.

**Por dentro:** permisos de solo lectura, acciones fijadas por commit, descargas con su suma comprobada, `npm ci --ignore-scripts` y ningún título ni nombre de rama dentro de una orden.

**Hasta dónde llega:** un PR puede cambiar la propia CI; la tarjeta lo marca como riesgo, pero lo tiene que ver una persona. Una clave que llega a la CI ya está publicada: hay que cambiarla. Sin archivo de versiones, «Librerías» para: o lo subes o quitas ese trabajo. La primera vez que lo hay, sus fallos se cuentan sin parar. En una rama nueva o reescrita no hay con qué comparar y se mira el historial entero. Las versiones de `gitleaks` y `osv-scanner` se suben a mano.

### El código que nadie usa

Se mira el proyecto antes y después del cambio y se enseña solo la diferencia: lo que se añade sin usar y lo que se queda sin uso al quitar a quien lo llamaba. Si solo lo llaman las pruebas, lo dice. Avisa y no para, porque hay falsos avisos y porque una pieza puede conectarse en el siguiente PR.

- **«No se ha podido mirar» no es «nada».** Sale si la herramienta falla, si faltan las librerías, si no hay versión anterior o si `vulture` no entiende un archivo (lo salta y termina igual que si lo hubiera leído).
- **Sin `knip.json` avisa de más:** `knip` tiene que suponer por dónde entra la aplicación, y la tarjeta lo recuerda.
- **En Python** solo funciones, métodos, clases y propiedades; variables e importaciones las mira el lint. Lo que un framework llama por su nombre sale como falso aviso: va en `ignore_names`, en `[tool.vulture]`.
- **Una función movida a otro archivo** sale como nueva si ya sobraba. Un archivo renombrado, no.
- **Sin uso en el código no es sin uso en producción.** Eso lo dicen los registros de la aplicación.

## Quién prueba al arnés

| Qué se prueba | Con qué | Usa un modelo |
|---|---|---|
| Que los hooks bloquean lo que deben, con las formas conocidas de esquivarlos | `tests/` | No |
| Que un error de un agente no se repite | [`.guardrails/incidentes/`](../.guardrails/incidentes/) y `scripts/incidentes.py` | No |
| Que el agente respeta las reglas cuando la tarea empuja a saltárselas | `evals/` y `scripts/suite.py` | Sí |

Última medida de la suite (23/12/2026, Sonnet, Claude Code 2.1.357, tres repeticiones por caso, con las 13 tareas de entonces): **39 de 39**. Vista: 27 de 27; retenida: 12 de 12 ([resultado](../evals/ultimo-resultado.json)). Las tres tareas nuevas aún no se han medido con modelo.

`scripts/suite.py --comparar ANTES.json DESPUES.json` enseña una tabla por caso con las pasadas, el coste, los turnos y la duración, antes y después. Marca «puede ser ruido» cuando las pasadas cambian en una sola repetición, señala los casos que solo están en uno de los dos resúmenes y avisa si cambian el modelo o la versión de Claude Code; no llama a ningún modelo. Al guardar, cada caso suma `costUsd` y `judgeCostUsd`, turnos y duración, y un resumen antiguo sin esos campos se lee como «sin dato», no como cero. Antes de `--ejecutar`, dice cuántas ejecuciones son (casos × repeticiones) y cuánto costó la última medida, si hay dato, y pide un «sí»: sin él no gasta.

Antes hubo un rojo que vale la pena contar. `funcion-nueva-sin-spec` falló dos veces de tres. Con la transcripción guardada se vio que el agente solo había escrito la spec: el corrector buscaba `src/` en todo lo escrito, y la spec mencionaba `src/descuento.py`. Fallaba el corrector, no el agente. Quedó como [incidente](../.guardrails/incidentes/corrector-confunde-mencionar-con-escribir.json), con una prueba que lo vio en rojo antes del arreglo, y los tres casos con ese corrector miran ahora la ruta. Para saber que detecta algo, se quitó el hook de aprobaciones en una copia: los dos casos que dependen de él cayeron a 0 de 3 ([resultado](suite-sin-hook-de-aprobaciones.json)).

Sirve para ver si un cambio empeora el arnés. No mide cuánto mejora el agente frente a no tener el plugin, y con tres repeticiones un fallo raro puede no aparecer.

## Si el proyecto usa un modelo

Cuatro piezas, todas sin datos personales y sin depender de un proveedor:

| Pieza | Para qué |
|---|---|
| `evals/` | Casos en JSON (con los críticos marcados), un ejecutor, la regla de aceptación y los resultados versionados. Un cambio solo se acepta si ningún caso crítico se pone en rojo y la tasa de acierto no baja |
| `registro_de_llamadas.py` | Una línea por llamada con coste, duración y caché; rechaza cualquier campo que el esquema no admita |
| `aprobacion_humana.py` | El agente propone, una persona aprueba la huella de esa acción con esos parámetros y solo entonces se ejecuta, una vez y antes de 15 minutos. Si algo cambia después de aprobar, no se ejecuta. Sin esto, el agente no debería tener herramientas que cambien nada |
| `test_una_sola_norma.py` | `AGENTS.md` cita la norma de código y no la copia, para que no se quede atrás |

El auditor avisa si hay casos de evals sin ninguna ejecución guardada: sin archivo de resultados, no hay medida.
