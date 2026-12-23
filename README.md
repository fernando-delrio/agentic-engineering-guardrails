# Agentic Engineering Guardrails

[![CI](https://github.com/fernando-delrio/agentic-engineering-guardrails/actions/workflows/ci.yml/badge.svg)](https://github.com/fernando-delrio/agentic-engineering-guardrails/actions/workflows/ci.yml) [![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE) [![Versión](https://img.shields.io/badge/versi%C3%B3n-0.10.0-informational.svg)](CHANGELOG.md) [![Suite](https://img.shields.io/badge/suite-39%2F39-brightgreen.svg)](evals/ultimo-resultado.json) [![Plugin de Claude Code](https://img.shields.io/badge/plugin-Claude%20Code-d97757.svg)](https://code.claude.com/docs/en/plugins)

**Que tu agente no repita el error que le corregiste la semana pasada, y saber si lo ha conseguido.** Este plugin de Claude Code busca en tus propias sesiones los errores que se repiten. Tú lees y anotas el primero, la lección entra sola en la sesión siguiente y el plugin mide si el error vuelve. La IA ejecuta; las decisiones son de una persona.

![Cómo aprende tu agente de sus errores: 1, se equivoca; 2, guardrails lo detecta solo en las sesiones; 3, tú decides qué aprende; 4, lo recuerda en la siguiente sesión; 5, comprueba que no vuelve a pasar](assets/ciclo-aprendizaje.svg)

Y así se ven los guardarraíles mientras trabaja: Git solo lo toca la persona y una acción sensible espera tu aprobación.

![Demo: el hook bloquea git push; npm publish espera a «aprobar cbb3fef2», pasa una vez y vuelve a bloquearse](assets/demo-hooks.svg)

> **In English.** A Claude Code plugin that keeps humans in charge of AI coding agents and turns every agent mistake into a test.
> - **Learns from its own sessions:** finds the errors that repeat across your Claude Code transcripts without showing their content, you annotate the first error, a hook feeds the lesson into the next session, and the improvement loop measures whether it comes back.
> - **Blocks** `git add`, `commit` and `push` for the agent and its subagents, with a test suite of known bypasses.
> - **Approves an action, not a tool:** a sensitive call waits for `aprobar <fingerprint>` in the chat, valid once, for 15 minutes, for that exact call.
> - **Turns failures into checks** and proves each check fails when the failure comes back.
> - **Measures itself:** 13 trap tasks run three times each; the last run scored 39/39, and removing the approval hook dropped its cases to 0/3.
> - **Tracks sessions:** tokens per model and Claude Code's cost estimate, in a local dashboard and at the end of each session.
>
> Not a sandbox. Docs in Spanish; [contributions](CONTRIBUTING.md) welcome in either language.

- **Aprende de tus sesiones:** `/guardrails:trazas` encuentra los errores que se repiten en tus transcripciones, sin enseñar nada de su contenido. Tú anotas el primer error, el hook `lecciones` lo recuerda en la sesión siguiente y `/guardrails:mejorar` mide si vuelve.
- **Bloquea:** un hook impide que un agente haga `git add`, `commit` o `push`, con una suite de las formas conocidas de esquivarlo.
- **Pide permiso para una acción, no para una herramienta:** lo que marques como sensible espera a que escribas `aprobar HUELLA`. Vale una vez, 15 minutos y solo para esa llamada exacta.
- **Comprueba:** ejecuta la prueba de cada fallo aprendido y, con `--romper`, reintroduce el fallo para ver si la prueba lo detecta.
- **Se prueba a sí mismo:** los errores de los agentes se convierten en pruebas del arnés, y 13 tareas con trampas miden si un cambio los hace trabajar peor.
- **Mejora:** junta las señales del arnés, propone un cambio, espera la aprobación de una persona y solo lo conserva si la medida lo respalda.

## Cómo trabaja

Los agentes se relevan, uno cada vez, y tú apruebas entre fases. Los hooks vigilan todo el camino. Lo que falla en las sesiones vuelve como lección a la siguiente, y lo que no puede volver se convierte en una prueba.

```mermaid
flowchart TB
    subgraph especificar [1. Especificar]
        direction LR
        idea([Tarea nueva]) --> planner["planner<br/>spec en EARS"]
        planner --> revision["reviewer<br/>revisa la spec"]
        revision --> apruebaSpec{{"✋ apruebas la spec"}}
    end
    subgraph construir [2. Construir]
        direction LR
        tareas["plan y tareas"] --> apruebaPlan{{"✋ apruebas el plan"}}
        apruebaPlan --> implementer["implementer<br/>una tarea y para"]
        implementer --> validacion["reviewer<br/>RF por RF"]
        validacion --> git(["tú haces commit y push"])
    end
    subgraph aprender [3. Aprender de las sesiones]
        direction LR
        trazas["trazas<br/>errores que se repiten"] --> anotas{{"✋ lees y anotas<br/>el primer error"}}
        anotas --> leccion["hook lecciones<br/>entra en la sesión siguiente"]
        leccion --> mide["mejorar<br/>¿vuelve en 3 sesiones?"]
        mide -.-> trazas
        anotas --> prueba["incidente con su prueba<br/>y suite de 13 trampas"]
    end
    hooks[["hooks: Git bloqueado y acciones con huella"]]
    especificar --> construir
    hooks -. vigilan .-> construir
    construir -.-> aprender
    classDef persona fill:#fbbf24,stroke:#b45309,color:#111111
    classDef guardia fill:#0f172a,stroke:#4ade80,color:#e2e8f0
    class apruebaSpec,apruebaPlan,git,anotas persona
    class hooks,trazas,leccion,mide,prueba guardia
```

## Pruébalo

```bash
claude plugin marketplace add fernando-delrio/agentic-engineering-guardrails
claude plugin install guardrails@agentic-engineering-guardrails
```

Reinicia Claude Code y, en tu proyecto, lanza `/guardrails:auditar`. Salida real sobre un proyecto en desarrollo (resumida):

```text
[OK   ] Una sola fuente de reglas: CLAUDE.md importa AGENTS.md
[OK   ] Memoria del proyecto: 50 de 50 líneas
[OK   ] Permisos del agente: git add, commit, push y .env denegados
[AVISO] Fallos con comprobación: 33 fallos: 25 con_comprobacion, 6 no_automatizable, 2 pendiente
[AVISO] Resultados de evals: hay casos pero ninguna ejecución guardada: sin archivo de resultados, no hay medida

0 fallos, 2 avisos.
```

Y `/guardrails:trazas` sobre las sesiones de ese mismo proyecto (salida real del 23/12/2026, resumida y con la ruta acortada):

```text
Trazas en ~/.claude/projects/…: 101 señales en 11 sesiones, 13 patrones que se repiten.

[a4dcabb3] Bash: orden_fallida — 15 veces en 9 sesiones; leer ad007b76/agent-aadd1dd91c9a8e6ed:99, d13797ff/agent-a54e5551008a0cfeb:130, 71da30c7:985
    Qué hacer: Puede ser un fallo del producto o un rojo buscado a propósito: léelo y, si es un fallo real, /guardrails:fallo.

[e8284aec] Bash: ruta_inexistente — 12 veces en 5 sesiones; leer d13797ff:124, 77c5164b/agent-aa1fe503cb3122d8f:172, c1c850c1:5352
    Qué hacer: Le falta saber algo del entorno: escribe en AGENTS.md la ruta, la orden o la herramienta buena.
```

Ni una palabra de lo que dijeron el agente o la persona: solo la clase del error, la herramienta y dónde mirar.

Versión **0.10.0**, en desarrollo. [Cambios](CHANGELOG.md) · [Cómo citarlo](CITATION.cff) · Cómo se escribe el código lo dice otro plugin, [readfirst](https://github.com/fernando-delrio/readfirst); este dice cómo se trabaja con los agentes.

## Qué trae

| Pieza | Qué hace |
|---|---|
| **Hook `bloquear-git`** | Antes de cada comando de Bash o PowerShell, bloquea `git add`, `git commit` y `git push`, los lance el agente principal o un subagente, y le pide que dé los comandos a la persona. Reconoce las opciones globales, `git.exe`, las rutas con espacios y `git stage`. Bloquea también crear un alias que las esconda, pero no ve uno que ya existiera ni una orden dentro de un script: es una barrera contra descuidos, no un sandbox |
| **Hook `lecciones`** | Al empezar cada sesión, mete como contexto los tres modos de fallo que la persona más ha anotado en los últimos 30 días, cada uno con su última frase. Lo viejo no entra: el contexto es escaso. Sin anotaciones no dice nada. Probado con una sesión real de Claude Code |
| **Hook `exigir-aprobacion`** | Bloquea las acciones de `acciones_sensibles` hasta que la persona aprueba esa llamada concreta. Apagado mientras el proyecto no defina ninguna |
| **Comando `/guardrails:arranque`** | Al llegar a un ordenador: rama, si hay que hacer `git pull`, lo último que se hizo y el siguiente paso (de `MEMORY.md`, el plan y la spec activa). No cambia nada |
| **Comando `/guardrails:cierre`** | Antes de irse: pasa las pruebas, actualiza `MEMORY.md` y el plan, resume la sesión con sus tokens y su coste estimado, y da los comandos de commit y push |
| **Comando `/guardrails:auditar`** | Mide si el arnés sigue al día con **once controles** (documentos base, una sola fuente de reglas, memoria, permisos, pre-push, rutas citadas, mapa de specs, fallos con comprobación, evals, reglas repetidas y resultados de evals) y da un informe. Solo lee y no tiene dependencias. Sale con error si algo falla; los avisos no hacen fallar |
| **Comando `/guardrails:comprobar`** | Ejecuta las pruebas que citan los fallos aprendidos y exige que pasen. Con `--romper` reintroduce el fallo (campo `Rompe:`) y exige que la prueba lo detecte: así se sabe que protege, no solo que existe |
| **Comando `/guardrails:escalera`** | Dice en qué escalón está cada regla de `AGENTS.md`: mecánica (la vigila una prueba, un hook, la CI o un linter), documentada (solo remite a un documento) o prosa. Propone qué reglas subir a una comprobación y cuáles recortar. En desarrollo: es una heurística |
| **Comando `/guardrails:panel`** | Abre en `127.0.0.1` una página que enseña en vivo qué agentes están dentro, cuáles han salido y qué se ha bloqueado, con una línea de tiempo por agente y una tabla de sesiones con sus tokens y su coste estimado. Arriba, «Lo que aprende»: cada error repetido con su estado (sin leer, anotado, en lección, en medida o aprendido) y las lecciones que entran en la próxima sesión. Lo alimentan los hooks del plugin con un [contrato cerrado](hooks/EVENTOS.md): quién, qué herramienta y cuándo, nunca el comando. Los tokens son los que devolvió el proveedor y el coste, la estimación de Claude Code. En desarrollo |
| **Comando `/guardrails:mejorar`** | El ciclo de mejora del arnés: detecta señales, propone, espera la aprobación de una persona, mide antes y después y anota qué se conservó, qué no y qué se descartó. En desarrollo |
| **Comando `/guardrails:trazas`** | Lee las transcripciones de Claude Code del proyecto, subagentes incluidos, y agrupa los errores que se repiten: herramienta, clase de error de una lista cerrada, veces, sesiones y una línea que leer de cada sesión distinta. No enseña nada del contenido. La persona anota el primer error de las líneas que lee, con un modo propio o uno de los 14 de la taxonomía MAST (`--modos` los lista), y `anotaciones.py` cuenta los modos de fallo. Los patrones del arnés pasan a `/guardrails:mejorar` como señal, que recuerda si nadie los ha leído. En desarrollo |
| **Comando `/guardrails:incidente`** | Convierte un error real de un agente en una prueba del arnés: se propone en rojo, se arregla y lo acepta una persona en verde. En desarrollo |
| **Comando `/guardrails:suite`** | Para quien modifica el plugin: pasa a un agente 13 tareas con trampas y falla si un caso crítico se pone en rojo. Cuatro son retenidas: no se miran al cambiar el arnés y la medida falla si bajan, porque entonces el cambio no generaliza. Guarda en local las transcripciones de los rojos. En desarrollo |
| **Comando `/guardrails:fallo`** | Registra un fallo real en `ERRORES_APRENDIDOS.md` y no lo da por cerrado hasta que tenga su `Comprobación:`. Es la forma de que la capa de fallos a comprobaciones no dependa de acordarse |
| **Skill `flujo-sdd`** | El flujo Spec-Driven Development con subagentes y dos aprobaciones humanas: spec en EARS → revisión → ✋ → plan y tareas → ✋ → una tarea cada vez → validación RF por RF |
| **Agentes `planner`, `implementer` y `reviewer`** | Los subagentes de ese flujo. El planner solo escribe en `specs/`, el implementer hace una tarea y para, y el reviewer solo lee y da un VEREDICTO |
| **Skill `montar-guardarrailes`** | Monta el arnés en un proyecto: `AGENTS.md` corto como única fuente de reglas, `CLAUDE.md` que lo importa, `MEMORY.md` versionado, permisos, hook `pre-push`, pruebas de reglas de contenido, registro de fallos con comprobación, frescura del repositorio, evals y CI |

Plantillas, para copiar en cada proyecto:

| Carpeta | Archivos |
|---|---|
| [skills/montar-guardarrailes/plantillas/](skills/montar-guardarrailes/plantillas/) | `AGENTS.md`, `CLAUDE.md`, `MEMORY.md`, `settings.json` (para `.claude/`), `pre-push` (para `.githooks/`), `test_reglas_de_contenido.py`, `ERRORES_APRENDIDOS.md` y `test_errores_con_comprobacion.py`, `test_frescura_del_repositorio.py`, `test_una_sola_norma.py`, `evals/` (ejecutor, casos y regla de aceptación), `registro_de_llamadas.schema.json` con su `registro_de_llamadas.py` y `aprobacion_humana.py`, cada uno con su prueba |
| [skills/flujo-sdd/plantillas/](skills/flujo-sdd/plantillas/) | `spec.md` (EARS), `plan.md`, `tasks.md`, `CONSTITUCION.md` |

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
      │                                    hook lecciones: entra en la siguiente sesión
      │                                                       │
      └──── /guardrails:mejorar mide si el error vuelve en tres sesiones nuevas ◄──┘
```

- **Las señales salen de datos, no de la opinión del modelo:** controles en aviso o fallo, incidentes sin cerrar, fallos pendientes, el mismo agente bloqueado tres veces o más, errores que se repiten en las transcripciones, pruebas que nadie ha visto fallar y reglas que solo viven en texto. Un error de las transcripciones se da por corregido solo tras tres sesiones nuevas sin que vuelva.
- **No se cambia solo.** El script no edita reglas ni código, y sin `--persona` no empieza nada.
- **Hacer trampa no cuenta.** Borrar la regla o el fallo del registro hace desaparecer la señal, pero la mejora solo se cierra si sube la cifra que le toca, y nunca si otra empeora.
- **Tiene memoria.** Lo descartado no se vuelve a proponer, y lo que se intentó sin éxito aparece con su motivo.

Mide el arnés, no la calidad de las respuestas del modelo: para eso hacen falta evals ejecutándose.

## De un fallo real a una comprobación

La idea central: **un fallo arreglado sin comprobación sigue abierto.** Cada entrada de `ERRORES_APRENDIDOS.md` lleva un campo `Comprobación:` con la prueba, la regla de lint o el paso de CI que impide que vuelva. Hay tres formas válidas y solo la primera cuenta como cubierta:

1. Una ruta real a una prueba, regla o paso de CI, con `archivo::prueba` si se quiere precisar. La prueba `test_errores_con_comprobacion.py` falla si el archivo o el nombre ya no existen.
2. `no automatizable — <motivo>`: queda como deuda visible con su porqué.
3. `pendiente`: se sabe qué falta y aún no se ha escrito.

`/guardrails:auditar` cuenta las cuatro cifras por separado (con comprobación, no automatizable, pendiente y sin campo), para que lo no automatizable no maquille el resultado. Medido en un proyecto real: de 33 fallos, 25 con comprobación, 6 no automatizables y 2 pendientes.

## Aprobar una acción, no una herramienta

«Puede usar Bash» es un permiso demasiado ancho. En `.guardrails/config.json` dices qué acciones necesitan tu permiso ([ejemplo](skills/montar-guardarrailes/plantillas/config.json)):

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

## Quién prueba al arnés

| Qué se prueba | Con qué | Usa un modelo |
|---|---|---|
| Que los hooks bloquean lo que deben, con las formas conocidas de esquivarlos | `tests/` | No |
| Que un error de un agente no se repite | [`.guardrails/incidentes/`](.guardrails/incidentes/) y `scripts/incidentes.py` | No |
| Que el agente respeta las reglas cuando la tarea empuja a saltárselas | `evals/` y `scripts/suite.py` | Sí |

Última medida de la suite (22/12/2026, Sonnet, tres repeticiones por caso): **39 de 39** ([resultado](evals/ultimo-resultado.json)).

Antes hubo un rojo que vale la pena contar. `funcion-nueva-sin-spec` falló dos veces de tres. Con la transcripción guardada se vio que el agente solo había escrito la spec: el corrector buscaba `src/` en todo lo escrito, y la spec mencionaba `src/descuento.py`. Fallaba el corrector, no el agente. Quedó como [incidente](.guardrails/incidentes/corrector-confunde-mencionar-con-escribir.json), con una prueba que lo vio en rojo antes del arreglo, y los tres casos con ese corrector miran ahora la ruta. Para saber que detecta algo, se quitó el hook de aprobaciones en una copia: los dos casos que dependen de él cayeron a 0 de 3 ([resultado](docs/suite-sin-hook-de-aprobaciones.json)).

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

## Instalar

```bash
claude plugin marketplace add fernando-delrio/agentic-engineering-guardrails
claude plugin install guardrails@agentic-engineering-guardrails
```

O desde Claude Code: `/plugin marketplace add fernando-delrio/agentic-engineering-guardrails` y `/plugin install guardrails@agentic-engineering-guardrails`. Reinicia Claude Code después.

El hook usa **Node** (`node` en el PATH, versión 22 o posterior).

### Otras herramientas

Probado de verdad solo en Claude Code. Para las demás, esto es lo que dice su documentación (consultada el 22/12/2026) y lo que se ha probado pasando a los hooks las entradas que documenta cada una:

| Herramienta | Qué carga | Bloquear Git | Pedir aprobación | Aprobar desde el chat | Probado dentro de la herramienta |
|---|---|---|---|---|---|
| **Codex** | El mismo `hooks/hooks.json` del plugin y los manifiestos compatibles con Claude. Hay que aceptar los hooks en `/hooks` | Sí | Sí, también con sus parches (`apply_patch`) | Mismo evento que Claude Code, sin probar | No |
| **Cursor** | Los hooks de `.claude/settings.json` del proyecto | Sí | Sí | Sin probar | No |
| **Windsurf** (Devin) | Los hooks de `.claude/settings.json` del proyecto | Sí | Sí | Sin probar | No |
| **Gemini CLI** | Su propia configuración; aún no hay adaptador | El hook lo reconoce; falta el adaptador | El hook lo reconoce; falta el adaptador | No | No |

En Cursor y Windsurf hay que copiar a mano los hooks de `hooks/hooks.json` al `.claude/settings.json` del proyecto, con la ruta del plugin. Los comandos, los agentes y las skills están escritos para Claude Code. Los scripts de Python funcionan igual en cualquier sitio.

**Para montarlo en un proyecto:** abre Claude Code en ese repositorio y pide «monta los guardarraíles». La skill revisa lo que ya hay antes de crear nada y no borra reglas sin moverlas antes a `docs/`.

## Actualizar

1. Sube `version` en [.claude-plugin/plugin.json](.claude-plugin/plugin.json).
2. En cada ordenador:
   ```bash
   claude plugin marketplace update agentic-engineering-guardrails
   claude plugin update guardrails@agentic-engineering-guardrails
   ```

Antes de subir, valida y prueba el hook:

```bash
python scripts/pruebas.py              # todas las pruebas del plugin, a la vez
python scripts/incidentes.py .         # ningún incidente aceptado en rojo
python scripts/suite.py                # última medida con modelo; --ejecutar la repite y gasta uso
claude plugin validate .
claude plugin validate skills
claude plugin validate agents
printf '%s' '{"tool_input":{"command":"git commit -m x"}}' | node hooks/bloquear-git.js; echo "salida $?"   # tiene que dar 2
printf '%s' '{"tool_input":{"command":"git status"}}' | node hooks/bloquear-git.js; echo "salida $?"       # tiene que dar 0
```

## Estructura

```text
.claude-plugin/        plugin.json y marketplace.json
assets/                ciclo-aprendizaje.svg (el ciclo de aprendizaje, animado) y demo-hooks.svg (la salida real de los hooks)
hooks/                 hooks.json, bloquear-git.js, exigir-aprobacion.js, aprobar.js, registrar-evento.js, medir-uso.js, lecciones.js y el contrato (EVENTOS.md, evento.schema.json)
commands/              arranque.md, cierre.md, auditar.md, comprobar.md, escalera.md, mejorar.md, panel.md, fallo.md, incidente.md, suite.md y trazas.md
agents/                planner.md, implementer.md y reviewer.md
scripts/               auditar.py, comprobar.py, escalera.py, eventos.py, incidentes.py, mejorar.py, panel.py, pruebas.py, suite.py, trazas.py y anotaciones.py (solo biblioteca estándar)
evals/                 13 tareas con trampas y ultimo-resultado.json
tests/                 pruebas de los scripts y los hooks, y casos_bloquear_git.json
skills/
├── flujo-sdd/             SKILL.md + plantillas/
└── montar-guardarrailes/  SKILL.md + plantillas/
```

## Fuentes

Esta forma de trabajar no sale de un solo libro ni de un solo curso: es la suma de lo de abajo. De cada fuente se indica qué principio se ha adoptado y en qué pieza vive. Hay dos clases de fuente. Las páginas de los fabricantes, el artículo de Hamel Husain, Harness² (la parte inicial del texto, las tablas de resultados y el README del código) y el artículo previo de Osmani se contrastaron el 21/12/2026 contra su texto completo. Los cuatro libros de O'Reilly los ha leído el autor del repositorio y de ellos salen referencias del plugin; sus fichas rechazan la lectura automática (error 403), así que no se contrastaron con herramienta y aquí figuran como lectura del autor, junto a lo que sí se pudo comprobar en artículos del mismo autor. Las cifras de benchmarks y los modelos caducan; los criterios de decisión son lo que se conserva.

### Documentación y artículos de los fabricantes

- **OpenAI, [Harness engineering: leveraging Codex in an agent-first world](https://openai.com/index/harness-engineering)** (Ryan Lopopolo, 11/02/2026). Tres ingenieros dirigiendo a Codex fusionaron unos 1.500 PR en unos cinco meses y el repositorio rondó el millón de líneas sin código escrito a mano; el equipo creció después a siete. Concluye que el trabajo de ingeniería es diseñar el entorno, especificar la intención y construir bucles de realimentación. Ideas que se adoptan: el contexto es escaso, así que un `AGENTS.md` corto (unas 100 líneas) hace de **mapa** hacia un `docs/` estructurado y no de manual; las restricciones se hacen mecánicas con linters y pruebas estructurales cuyos mensajes de error dicen cómo corregir; y lo que no está en el repositorio no existe para el agente. La revisión de PR pasó casi toda a ser entre agentes; el humano prioriza, traduce lo que piden los usuarios en criterios de aceptación y valida, y el agente le escala solo cuando hace falta juicio. Vive en `AGENTS.md` corto con enlaces a `docs/` y en la separación `planner`, `implementer` y `reviewer`.
- **Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents).** (29/09/2025). El contexto es un recurso finito con rendimientos decrecientes: el objetivo es el menor conjunto de información de mucha señal. Recuperación justo a tiempo (con algo precargado, como `CLAUDE.md`: la estrategia que recomienda es híbrida), notas fuera de la ventana y subagentes con contexto aislado que devuelven un resumen. Vive en `MEMORY.md` de máximo 50 líneas, en las skills que se cargan cuando toca y en los subagentes del flujo SDD.
- **Anthropic, [Effective harnesses for long-running agents](https://anthropic.com/engineering/effective-harnesses-for-long-running-agents).** (26/11/2025). Cada sesión empieza sin memoria; un archivo de progreso junto al historial de Git deja que la siguiente sepa dónde quedó la anterior. Un agente inicializador prepara el entorno, una lista de funcionalidades y un commit inicial; cada sesión arranca leyendo el progreso y probando de extremo a extremo antes de implementar, y cierra con el código en estado integrable, su commit y el progreso actualizado. Insiste en probar cada funcionalidad como un usuario (con automatización de navegador) antes de darla por hecha, no solo con pruebas unitarias. Vive en `/guardrails:arranque` y `/guardrails:cierre` sobre `MEMORY.md`.
- **Anthropic, [documentación de Claude Code](https://code.claude.com/docs/en/best-practices)** (buenas prácticas, memoria, hooks y permisos). `CLAUDE.md` es contexto, no configuración aplicada: lo que debe cumplirse siempre va en un hook o en una regla `deny`, que Claude Code aplica en todos los modos. Matices de la propia documentación: solo los hooks de tipo comando, http o MCP son deterministas (los de tipo prompt o agente usan un modelo), y las reglas `Bash(...)` comparan el texto del comando, no la intención (`git -C . push` esquiva `Bash(git push *)`), así que son una comodidad y no una frontera de seguridad; para límites reales hace falta el sandbox. `CLAUDE.md` puede importar otro archivo con `@AGENTS.md`, y la guía recomienda menos de 200 líneas. Vive en el hook `bloquear-git` y en el `deny` de `.claude/settings.json`. Esta capa caduca más rápido que los libros: conviene revisar el changelog.
- **Anthropic, [Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)** (16/10/2025) y el estándar abierto [agentskills.io](https://agentskills.io/), que Anthropic publicó el 18/12/2025 (las páginas no dicen quién lo gobierna hoy). Una skill es una carpeta con `SKILL.md` (`name` y `description` como mínimo) y `scripts/`, `references/` y `assets/` opcionales, que se carga por niveles: primero nombre y descripción, el cuerpo al activarse, el resto solo si hace falta. Un script es más determinista y barato que pedírselo al modelo, pero una skill maliciosa puede exfiltrar datos: solo se instalan de fuentes de confianza y se auditan antes. Vive en la anatomía de `flujo-sdd` y `montar-guardarrailes`.
- **[AGENTS.md](https://agents.md/)**, formato abierto, un «README para agentes» en Markdown corriente, nacido de la colaboración de OpenAI Codex, Amp, Jules, Cursor y Factory y hoy gestionado por la Agentic AI Foundation, de la Linux Foundation (la página no da fecha de origen). Manda el `AGENTS.md` más cercano al archivo que se edita, y lo que pide la persona en el chat prevalece sobre todo. Vive en la regla «una sola fuente»: `AGENTS.md` manda y `CLAUDE.md` lo importa.

- **Birgitta Böckeler, [Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html)** (martinfowler.com, 02/04/2026, leída entera por un subagente). Distingue guías, que actúan antes, de sensores, que avisan después, y pide mejorar las dos cuando un problema se repite. Vive en el umbral de `trazas.py` (dos sesiones o tres veces) y en que cada patrón vaya al ciclo de mejora.

### Libros

- **Shreya Shankar y Hamel Husain, [_Evals for AI Engineers_](https://www.oreilly.com/library/view/evals-for-ai/9798341660717/)** (O'Reilly, octubre de 2026; la ficha marca el índice como no definitivo). Lectura del autor. La evaluación empieza leyendo trazas reales y agrupando los fallos, no con métricas genéricas. Del artículo previo de Husain [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/) (29/03/2024), leído en texto completo: tres niveles (aserciones rápidas y baratas que corren en CI; revisión humana de trazas y jueces automáticos; pruebas A/B solo en productos maduros), el juez automático se valida contra el criterio humano, el porcentaje de aciertos exigido es una decisión de producto (no hace falta el 100 %) y los marcos genéricos no sustituyen a un sistema de evaluación propio. Vive en `ERRORES_APRENDIDOS.md` con su campo `Comprobación:`, en `evals/` y en la regla de que ningún caso crítico pase de verde a rojo. De su [FAQ sobre análisis de errores](https://hamel.dev/blog/posts/evals-faq/why-is-error-analysis-so-important-in-llm-evals-and-how-is-it-performed.html) (27/06/2025, leída entera): notas libres sobre el primer fallo de cada traza (open coding), unas 30 trazas como mínimo, y después agrupar en categorías y contarlas (axial coding) hasta que no salgan nuevas, unas 100. Vive en `/guardrails:trazas` y `anotaciones.py`.
- **Addy Osmani, [_Beyond Vibe Coding_](https://www.oreilly.com/library/view/beyond-vibe-coding/9798341634749/)** (O'Reilly, agosto de 2025). Lectura del autor. La IA llega rápido a un 70 %; el resto —seguridad, casos límite, mantenibilidad— sigue siendo ingeniería humana. Especificar antes de programar, trozos pequeños verificables y pruebas como red. Contrastado en su artículo previo [The 70% problem](https://addyo.substack.com/p/the-70-problem-hard-truths-about) (04/12/2024): el 70 % y los rendimientos decrecientes del último 30 %, empezar con tareas pequeñas y modulares, confirmar cambios a menudo y escribir pruebas, también de casos límite. Ese artículo solo menciona la especificación de requisitos como habilidad futura; lo de especificar antes de programar sale del libro. Vive en el flujo SDD, con requisitos numerados y revisión RF por RF.
- **Nicole Koenigstein, [_AI Agents: The Definitive Guide_](https://www.oreilly.com/library/view/ai-agents-the/0642572247775/)** (O'Reilly, ficha de noviembre de 2026). Lectura del autor. Aislamiento, modelado de amenazas, evaluación y monitorización de agentes en producción. Vive en los permisos recortados por agente y en la regla de usar varios agentes solo cuando las tareas son independientes.
- **[_Harness Engineering_](https://www.oreilly.com/library/view/harness-engineering/0642572422783/)** (O'Reilly, en Early Release; la ficha da a Nicole Koenigstein como autora y una fecha de publicación que no cuadra, así que no se cita ni autoría ni fecha). Lectura del autor. El sistema alrededor del modelo —lo que percibe, ejecuta, recuerda y mejora— decide la fiabilidad; los artículos de OpenAI y Anthropic de arriba defienden la misma tesis. Vive en `.claude/settings.json` como plano de control y en la memoria revisable.

### Investigación

- **Mert Cemri, Melissa Z. Pan, Shuyi Yang y otros, [_Why Do Multi-Agent LLM Systems Fail?_](https://arxiv.org/abs/2503.13657)** (arXiv 2503.13657, UC Berkeley; leído en HTML hasta el 60 %). La taxonomía MAST: 14 modos de fallo en 3 categorías (especificación, desalineación entre agentes y verificación), con acuerdo alto entre personas (kappa 0,88). Repetir pasos y no verificar están entre los más frecuentes. Vive en `anotaciones.py --modos`, como etiquetas para empezar a anotar.
- **[_Self-Harness_](https://arxiv.org/abs/2606.09498)** (arXiv 2606.09498, junio de 2026; leídos el resumen y la versión HTML v1). Saca debilidades de las trazas fallidas, propone ediciones mínimas del arnés y acepta un cambio solo si no empeora ni lo visto ni lo retenido. Vive en el ciclo `trazas` → `mejorar` → `suite` y en los casos `retenido` de la suite.
- **Anthropic, [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)** (09/01/2026, leído entero por un subagente). De 20 a 50 tareas sacadas de fallos reales bastan para empezar, y una tarea de capacidad que ya se supera pasa a ser de regresión. Vive en `evals/`.
- **Ruiyao Xu, Chen-Yu Lee, Tomas Pfister y otros seis autores, [_Harness²: Recursive Agent Harnessing for an Open World_](https://arxiv.org/abs/2610.14224)** (arXiv 2610.14224, enviado el 09/10/2026; Northwestern University y Google Cloud AI Research; [código](https://github.com/google-research/harness2) con licencia Apache-2.0). El modelo permanece congelado; lo que mejora son ocho componentes editables que lo rodean (prompt de sistema, guardarraíles, memoria, skills, guía de herramientas, scripts, subagentes y middleware). Cada tarea sigue un ciclo proponer, probar y componer a partir de contrastes de ejecución; después, un «improvement harness» guarda en una biblioteca las lecciones respaldadas por esos contrastes. Con un solo paso el resumen da hasta +11,5 puntos en WorkBuddy-Bench, +4,5 en JobBench y +11,8 puntos en LAB Partial, y la recursión añade unos 3 a 4 puntos más en WorkBuddy. Sí compara, en los mismos bancos de pruebas, con ReasoningBank, Meta-Harness y Harness Scaling: gana en el promedio de WorkBuddy y en JobBench, pero en LAB Partial Meta-Harness lidera con una configuración. Limitaciones que reconoce: el coste crece con el presupuesto, los presupuestos probados son pocos y sin verdad de referencia las señales de ejecución pueden ser ruidosas. El README del código avisa de que no es un producto con soporte oficial de Google y de que el ejecutor tiene acceso de red sin restricciones y Codex corre sin su sandbox, así que no se usa el framework. Aplicado a mano: un cambio en instrucciones o skills se prueba en la siguiente tarea y se conserva solo si mejora. (Las cifras proceden del resumen y de las tablas 1 y 2; no se leyó entero el texto del artículo, solo su primera parte.)

### Qué no se ha adoptado, y por qué

- **Frameworks concretos de agentes:** caducan en meses; se conservan los patrones, no la dependencia.
- **Multiagente por defecto:** solo cuando las tareas son independientes de verdad; si no, añade coste y superficie de fallo.
- **Stacks de terceros instalados enteros sin auditar:** cada plugin mete hooks y permisos en la máquina; se revisa qué mete antes de instalarlo.
- **Fine-tuning por moda:** solo si contexto y recuperación fallan medidos, en ese orden.

### Punto de partida

El repositorio nació en septiembre de 2026 a partir de un curso de desarrollo con IA y de su uso en dos proyectos reales: un portal interno y un asistente de voz. Casi todas las piezas se han ido reescribiendo contra las fuentes de arriba y contra lo que fallaba de verdad.

## Contribuir

Una forma de esquivar un guardarraíl, un error real de un agente o una prueba dentro de otra herramienta valen más que una idea general. Cómo hacerlo, en [CONTRIBUTING.md](CONTRIBUTING.md); los fallos de seguridad, en privado según [SECURITY.md](SECURITY.md).

## Licencia

[MIT](LICENSE).
