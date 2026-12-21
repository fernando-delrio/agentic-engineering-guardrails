# agentic-engineering-guardrails

Guardarraíles para trabajar con agentes de IA (Claude Code, Codex…) sin perder el control del proyecto. Es un **plugin de Claude Code** (`guardrails`) más plantillas para montar el arnés en cada repositorio.

Sale del *Curso de Desarrollo con IA* de BIG school (harness engineering, Spec-Driven Development, multiagentes) y de lo que se probó en `tools_equip` y `primer-equipo-ai`. La regla de oro del curso, que es también la de Fernando: **la IA ejecuta, pero el responsable del proyecto eres tú.**

Versión actual: **0.4.0**. Los cambios, en [CHANGELOG.md](CHANGELOG.md); lo que podría venir después, en [ESTUDIO_DE_FUTURO.md](ESTUDIO_DE_FUTURO.md).

Va junto a [fernando-stack](https://github.com/fernando-delrio/fernando-stack): ese plugin dice **cómo se escribe el código**; este, **cómo se trabaja con los agentes**.

## Qué trae

| Pieza | Qué hace |
|---|---|
| **Hook `bloquear-git`** | Antes de cada comando de Bash o PowerShell, bloquea `git add`, `git commit` y `git push`, los lance Claude o un subagente, y le pide que dé los comandos a Fernando. Es la regla «Git es de Fernando» hecha código, en todos los proyectos |
| **Comando `/guardrails:arranque`** | Al llegar a un ordenador: rama, si hay que hacer `git pull`, lo último que se hizo y el siguiente paso (de `MEMORY.md`, el plan y la spec activa). No cambia nada |
| **Comando `/guardrails:cierre`** | Antes de irse: pasa las pruebas, actualiza `MEMORY.md` y el plan, resume la sesión y da los comandos de commit y push |
| **Comando `/guardrails:auditar`** | Mide si el arnés sigue al día con **once controles** (documentos base, una sola fuente de reglas, memoria, permisos, pre-push, rutas citadas, mapa de specs, fallos con comprobación, evals, reglas repetidas y resultados de evals) y da un informe. Solo lee y no tiene dependencias. Sale con error si algo falla; los avisos no hacen fallar |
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
4. **Registrar un fallo:** `/guardrails:fallo` escribe la entrada y exige su comprobación.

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
python -m unittest discover -s tests   # el auditor (24 pruebas)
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
commands/              arranque.md, cierre.md, auditar.md y fallo.md
agents/                planner.md, implementer.md y reviewer.md
scripts/               auditar.py (el auditor, solo biblioteca estándar)
tests/                 pruebas del auditor
skills/
├── flujo-sdd/             SKILL.md + plantillas/
└── montar-guardarrailes/  SKILL.md + plantillas/
```

## Historia

El repositorio se empezó en septiembre de 2026 y se perdió sin llegar a subirse. Se rehízo el 08/10/2026 a partir del plan de `tools_equip` (`doc/mejora-proyecto-contexto-agentes.md`), de sus agentes SDD y de los guardarraíles de `primer-equipo-ai`. **Si aparece la versión original** (quizá en `F:\dev` del ordenador de casa), compararla con esta antes de tirarla: puede tener piezas que aquí faltan.
