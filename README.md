# agentic-engineering-guardrails

Guardarraíles para trabajar con agentes de IA (Claude Code, Codex…) sin perder el control del proyecto. Es un **plugin de Claude Code** (`guardrails`) más plantillas para montar el arnés en cada repositorio.

Sale de lo que se probó trabajando en `tools_equip` y `primer-equipo-ai` y de las fuentes de abajo, contrastadas en diciembre de 2026. La regla de oro: **la IA ejecuta, pero el responsable del proyecto eres tú.**

Versión actual: **0.5.0**. Los cambios, en [CHANGELOG.md](CHANGELOG.md); lo que podría venir después, en [ESTUDIO_DE_FUTURO.md](ESTUDIO_DE_FUTURO.md).

Va junto a [fernando-stack](https://github.com/fernando-delrio/fernando-stack): ese plugin dice **cómo se escribe el código**; este, **cómo se trabaja con los agentes**.

## Qué trae

| Pieza | Qué hace |
|---|---|
| **Hook `bloquear-git`** | Antes de cada comando de Bash o PowerShell, bloquea `git add`, `git commit` y `git push`, los lance Claude o un subagente, y le pide que dé los comandos a Fernando. Es la regla «Git es de Fernando» hecha código, en todos los proyectos |
| **Comando `/guardrails:arranque`** | Al llegar a un ordenador: rama, si hay que hacer `git pull`, lo último que se hizo y el siguiente paso (de `MEMORY.md`, el plan y la spec activa). No cambia nada |
| **Comando `/guardrails:cierre`** | Antes de irse: pasa las pruebas, actualiza `MEMORY.md` y el plan, resume la sesión y da los comandos de commit y push |
| **Comando `/guardrails:auditar`** | Mide si el arnés sigue al día con **once controles** (documentos base, una sola fuente de reglas, memoria, permisos, pre-push, rutas citadas, mapa de specs, fallos con comprobación, evals, reglas repetidas y resultados de evals) y da un informe. Solo lee y no tiene dependencias. Sale con error si algo falla; los avisos no hacen fallar |
| **Comando `/guardrails:comprobar`** | Ejecuta las pruebas que citan los fallos aprendidos y exige que pasen. Con `--romper` reintroduce el fallo (campo `Rompe:`) y exige que la prueba lo detecte: así se sabe que protege, no solo que existe |
| **Comando `/guardrails:fallo`** | Registra un fallo real en `ERRORES_APRENDIDOS.md` y no lo da por cerrado hasta que tenga su `Comprobación:`. Es la forma de que la capa de fallos a comprobaciones no dependa de acordarse |
| **Skill `flujo-sdd`** | El flujo Spec-Driven Development con subagentes y dos aprobaciones de Fernando: spec en EARS → revisión → ✋ → plan y tareas → ✋ → una tarea cada vez → validación RF por RF |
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

## De un fallo real a una comprobación

La idea central: **un fallo arreglado sin comprobación sigue abierto.** Cada entrada de `ERRORES_APRENDIDOS.md` lleva un campo `Comprobación:` con la prueba, la regla de lint o el paso de CI que impide que vuelva. Hay tres formas válidas y solo la primera cuenta como cubierta:

1. Una ruta real a una prueba, regla o paso de CI, con `archivo::prueba` si se quiere precisar. La prueba `test_errores_con_comprobacion.py` falla si el archivo o el nombre ya no existen.
2. `no automatizable — <motivo>`: queda como deuda visible con su porqué.
3. `pendiente`: se sabe qué falta y aún no se ha escrito.

`/guardrails:auditar` cuenta las cuatro cifras por separado (con comprobación, no automatizable, pendiente y sin campo), para que lo no automatizable no maquille el resultado. Medido en la tienda: de 33 fallos, 25 con comprobación, 6 no automatizables y 2 pendientes.

## Si el proyecto usa un modelo

Cuatro piezas, todas sin datos personales y sin depender de un proveedor:

| Pieza | Para qué |
|---|---|
| `evals/` | Casos en JSON (con los críticos marcados), un ejecutor, la regla de aceptación y los resultados versionados. Un cambio solo se acepta si ningún caso crítico se pone en rojo y la tasa de acierto no baja |
| `registro_de_llamadas.py` | Una línea por llamada con coste, duración y caché; rechaza cualquier campo que el esquema no admita |
| `aprobacion_humana.py` | El agente propone, una persona aprueba y solo entonces se ejecuta. Sin esto, el agente no debería tener herramientas que cambien nada |
| `test_una_sola_norma.py` | `AGENTS.md` cita la norma de código y no la copia, para que no se quede atrás |

El auditor avisa si hay casos de evals sin ninguna ejecución guardada: sin archivo de resultados, no hay medida.

## Instalar

El repositorio es privado: el ordenador tiene que poder clonarlo con Git.

```bash
claude plugin marketplace add fernando-delrio/agentic-engineering-guardrails
claude plugin install guardrails@agentic-engineering-guardrails
```

O desde Claude Code: `/plugin marketplace add fernando-delrio/agentic-engineering-guardrails` y `/plugin install guardrails@agentic-engineering-guardrails`. Reinicia Claude Code después.

El hook usa **Node** (`node` en el PATH, versión 22 o posterior).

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
python -m unittest discover -s tests   # el auditor (36 pruebas)
claude plugin validate .
claude plugin validate skills
claude plugin validate agents
printf '%s' '{"tool_input":{"command":"git commit -m x"}}' | node hooks/bloquear-git.js; echo "salida $?"   # tiene que dar 2
printf '%s' '{"tool_input":{"command":"git status"}}' | node hooks/bloquear-git.js; echo "salida $?"       # tiene que dar 0
```

## Estructura

```text
.claude-plugin/        plugin.json y marketplace.json
hooks/                 hooks.json y bloquear-git.js
commands/              arranque.md, cierre.md, auditar.md, comprobar.md y fallo.md
agents/                planner.md, implementer.md y reviewer.md
scripts/               auditar.py y comprobar.py (solo biblioteca estándar)
tests/                 pruebas del auditor
skills/
├── flujo-sdd/             SKILL.md + plantillas/
└── montar-guardarrailes/  SKILL.md + plantillas/
```

## Fuentes

Esta forma de trabajar no sale de un solo libro ni de un solo curso: es la suma de lo de abajo. De cada fuente se indica qué principio se ha adoptado y en qué pieza vive. Todas se comprobaron en diciembre de 2026 contra su ficha o su página; las cifras de benchmarks y los modelos caducan, los criterios de decisión son lo que se conserva.

### Documentación y artículos de los fabricantes

- **OpenAI, [Harness engineering: leveraging Codex in an agent-first world](https://openai.com/index/harness-engineering)** (11/02/2026). Un equipo de tres personas sacó cerca de un millón de líneas con agentes y concluyó que el trabajo de ingeniería es diseñar el entorno, especificar la intención y construir bucles de realimentación. Dos ideas: el contexto es escaso, así que se da un **mapa y no un manual**, y la revisión entre agentes necesita al humano en las decisiones. Vive en `AGENTS.md` corto con enlaces a `docs/` y en la separación `planner`, `implementer` y `reviewer`.
- **Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents).** El contexto es un recurso finito con rendimientos decrecientes: el objetivo es el menor conjunto de información de mucha señal. Recuperación justo a tiempo, notas fuera de la ventana y subagentes con contexto aislado. Vive en `MEMORY.md` de máximo 50 líneas, en las skills que se cargan cuando toca y en los subagentes del flujo SDD.
- **Anthropic, [Effective harnesses for long-running agents](https://anthropic.com/engineering/effective-harnesses-for-long-running-agents).** Cada sesión empieza sin memoria; un archivo de progreso junto al historial de Git deja que la siguiente sepa dónde quedó la anterior. Vive en `/guardrails:arranque` y `/guardrails:cierre` sobre `MEMORY.md`.
- **Anthropic, [Claude Code best practices](https://www.anthropic.com/engineering/claude-code-best-practices)** y la documentación y notas de versión de Claude Code. `CLAUDE.md` es consejo; los hooks y las reglas de denegación se cumplen siempre. Vive en el hook `bloquear-git` y en el `deny` de `.claude/settings.json`. Esta capa caduca más rápido que los libros: conviene revisar el changelog.
- **Anthropic, [Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)** y el estándar abierto [agentskills.io](https://agentskills.io/) (diciembre de 2025). Una skill es una carpeta con `SKILL.md`, y `scripts/`, `references/` y `assets/` opcionales, que se carga por niveles. Vive en la anatomía de `flujo-sdd` y `montar-guardarrailes`.
- **[AGENTS.md](https://agents.md/)**, formato abierto para instrucciones a agentes (OpenAI, agosto de 2025; hoy bajo la Linux Foundation). Vive en la regla «una sola fuente»: `AGENTS.md` manda y `CLAUDE.md` lo importa.

### Libros

- **Shreya Shankar y Hamel Husain, [_Evals for AI Engineers_](https://www.oreilly.com/library/view/evals-for-ai/9798341660717/)** (O'Reilly, octubre de 2026; la ficha marca el índice como no definitivo). La evaluación empieza leyendo trazas reales y agrupando los fallos, no con métricas genéricas. Husain lo adelantó en [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/) (marzo de 2024). Vive en `ERRORES_APRENDIDOS.md` con su campo `Comprobación:`, en `evals/` y en la regla de que ningún caso crítico pase de verde a rojo.
- **Addy Osmani, [_Beyond Vibe Coding_](https://www.oreilly.com/library/view/beyond-vibe-coding/9798341634749/)** (O'Reilly, agosto de 2025). La IA llega rápido a un 70 %; el resto —seguridad, casos límite, mantenibilidad— sigue siendo ingeniería humana. Especificar antes de programar, trozos pequeños verificables y pruebas como red. Vive en el flujo SDD, con requisitos numerados y revisión RF por RF.
- **Nicole Koenigstein, [_AI Agents: The Definitive Guide_](https://www.oreilly.com/library/view/ai-agents-the/0642572247775/)** (O'Reilly, ficha de noviembre de 2026). Aislamiento, modelado de amenazas, evaluación y monitorización de agentes en producción; sostiene que los sistemas multiagente fallan sobre todo porque los errores se propagan. Vive en los permisos recortados por agente y en la regla de usar varios agentes solo cuando las tareas son independientes.
- **[_Harness Engineering_](https://www.oreilly.com/library/view/harness-engineering/0642572422783/)** (O'Reilly, en Early Release; la ficha da a Nicole Koenigstein como autora y una fecha de publicación que no cuadra, así que conviene mirarla antes de citarla). El sistema alrededor del modelo —lo que percibe, ejecuta, recuerda y mejora— decide la fiabilidad. Vive en `.claude/settings.json` como plano de control y en la memoria revisable.

### Investigación

- **Xu, Lee, Pfister y otros, [_Harness²: Recursive Agent Harnessing for an Open World_](https://arxiv.org/pdf/2610.14224)** (arXiv 2610.14224, octubre de 2026; Northwestern y Google Cloud AI Research; [código](https://raw.githubusercontent.com/google-research/harness2/HEAD/README.md) con licencia Apache-2.0). El modelo no aprende; aprenden los archivos que lo rodean, con un ciclo proponer, probar y componer. Aplicado a mano: un cambio en instrucciones o skills se prueba en la siguiente tarea y se conserva solo si mejora. Las cifras vienen de resúmenes secundarios y el artículo no compara con otros métodos parecidos en un mismo banco de pruebas. No se usa el framework: es código de investigación.

### Qué no se ha adoptado, y por qué

- **Frameworks concretos de agentes:** caducan en meses; se conservan los patrones, no la dependencia.
- **Multiagente por defecto:** solo cuando las tareas son independientes de verdad; si no, añade coste y superficie de fallo.
- **Stacks de terceros instalados enteros sin auditar:** cada plugin mete hooks y permisos en la máquina; se revisa qué mete antes de instalarlo.
- **Fine-tuning por moda:** solo si contexto y recuperación fallan medidos, en ese orden.

### Punto de partida

El repositorio nació en septiembre de 2026 a partir de un curso de desarrollo con IA (BIG school) y de las pruebas en `tools_equip`. Casi todas las piezas se han ido reescribiendo contra las fuentes de arriba y contra lo que fallaba de verdad; el curso queda como origen, no como referencia.

## Historia

El repositorio se empezó en septiembre de 2026 y se perdió sin llegar a subirse. Se rehízo el 08/10/2026 a partir del plan de `tools_equip` (`doc/mejora-proyecto-contexto-agentes.md`), de sus agentes SDD y de los guardarraíles de `primer-equipo-ai`. **Si aparece la versión original** (quizá en `F:\dev` del ordenador de casa), compararla con esta antes de tirarla: puede tener piezas que aquí faltan.
