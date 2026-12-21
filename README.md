# agentic-engineering-guardrails

Guardarraíles para trabajar con agentes de IA (Claude Code, Codex…) sin perder el control del proyecto. Es un **plugin de Claude Code** (`guardrails`) más plantillas para montar el arnés en cada repositorio.

Sale de lo que se probó trabajando en `tools_equip` y `primer-equipo-ai` y de las fuentes de abajo, contrastadas en diciembre de 2026. La regla de oro: **la IA ejecuta, pero el responsable del proyecto eres tú.**

Versión actual: **0.6.0**. Los cambios, en [CHANGELOG.md](CHANGELOG.md); lo que podría venir después, en [ESTUDIO_DE_FUTURO.md](ESTUDIO_DE_FUTURO.md).

Va junto a [fernando-stack](https://github.com/fernando-delrio/fernando-stack): ese plugin dice **cómo se escribe el código**; este, **cómo se trabaja con los agentes**.

## Qué trae

| Pieza | Qué hace |
|---|---|
| **Hook `bloquear-git`** | Antes de cada comando de Bash o PowerShell, bloquea `git add`, `git commit` y `git push`, los lance Claude o un subagente, y le pide que dé los comandos a Fernando. Es la regla «Git es de Fernando» hecha código, en todos los proyectos |
| **Comando `/guardrails:arranque`** | Al llegar a un ordenador: rama, si hay que hacer `git pull`, lo último que se hizo y el siguiente paso (de `MEMORY.md`, el plan y la spec activa). No cambia nada |
| **Comando `/guardrails:cierre`** | Antes de irse: pasa las pruebas, actualiza `MEMORY.md` y el plan, resume la sesión y da los comandos de commit y push |
| **Comando `/guardrails:auditar`** | Mide si el arnés sigue al día con **once controles** (documentos base, una sola fuente de reglas, memoria, permisos, pre-push, rutas citadas, mapa de specs, fallos con comprobación, evals, reglas repetidas y resultados de evals) y da un informe. Solo lee y no tiene dependencias. Sale con error si algo falla; los avisos no hacen fallar |
| **Comando `/guardrails:comprobar`** | Ejecuta las pruebas que citan los fallos aprendidos y exige que pasen. Con `--romper` reintroduce el fallo (campo `Rompe:`) y exige que la prueba lo detecte: así se sabe que protege, no solo que existe |
| **Comando `/guardrails:escalera`** | Dice en qué escalón está cada regla de `AGENTS.md`: mecánica (la vigila una prueba, un hook, la CI o un linter), documentada (solo remite a un documento) o prosa. Propone qué reglas subir a una comprobación y cuáles recortar. En desarrollo: es una heurística |
| **Comando `/guardrails:panel`** | Abre en `127.0.0.1` una página que enseña en vivo qué agentes están dentro, cuáles han salido y qué se ha bloqueado, con una línea de tiempo por agente. Lo alimentan los hooks del plugin, que solo apuntan quién, qué herramienta y cuándo, nunca el comando. En desarrollo |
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
commands/              arranque.md, cierre.md, auditar.md, comprobar.md, escalera.md, panel.md y fallo.md
agents/                planner.md, implementer.md y reviewer.md
scripts/               auditar.py, comprobar.py, escalera.py y panel.py (solo biblioteca estándar; el panel lleva su panel.html)
tests/                 pruebas del auditor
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

### Libros

- **Shreya Shankar y Hamel Husain, [_Evals for AI Engineers_](https://www.oreilly.com/library/view/evals-for-ai/9798341660717/)** (O'Reilly, octubre de 2026; la ficha marca el índice como no definitivo). Lectura del autor. La evaluación empieza leyendo trazas reales y agrupando los fallos, no con métricas genéricas. Del artículo previo de Husain [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/) (29/03/2024), leído en texto completo: tres niveles (aserciones rápidas y baratas que corren en CI; revisión humana de trazas y jueces automáticos; pruebas A/B solo en productos maduros), el juez automático se valida contra el criterio humano, el porcentaje de aciertos exigido es una decisión de producto (no hace falta el 100 %) y los marcos genéricos no sustituyen a un sistema de evaluación propio. Vive en `ERRORES_APRENDIDOS.md` con su campo `Comprobación:`, en `evals/` y en la regla de que ningún caso crítico pase de verde a rojo.
- **Addy Osmani, [_Beyond Vibe Coding_](https://www.oreilly.com/library/view/beyond-vibe-coding/9798341634749/)** (O'Reilly, agosto de 2025). Lectura del autor. La IA llega rápido a un 70 %; el resto —seguridad, casos límite, mantenibilidad— sigue siendo ingeniería humana. Especificar antes de programar, trozos pequeños verificables y pruebas como red. Contrastado en su artículo previo [The 70% problem](https://addyo.substack.com/p/the-70-problem-hard-truths-about) (04/12/2024): el 70 % y los rendimientos decrecientes del último 30 %, empezar con tareas pequeñas y modulares, confirmar cambios a menudo y escribir pruebas, también de casos límite. Ese artículo solo menciona la especificación de requisitos como habilidad futura; lo de especificar antes de programar sale del libro. Vive en el flujo SDD, con requisitos numerados y revisión RF por RF.
- **Nicole Koenigstein, [_AI Agents: The Definitive Guide_](https://www.oreilly.com/library/view/ai-agents-the/0642572247775/)** (O'Reilly, ficha de noviembre de 2026). Lectura del autor. Aislamiento, modelado de amenazas, evaluación y monitorización de agentes en producción. Vive en los permisos recortados por agente y en la regla de usar varios agentes solo cuando las tareas son independientes.
- **[_Harness Engineering_](https://www.oreilly.com/library/view/harness-engineering/0642572422783/)** (O'Reilly, en Early Release; la ficha da a Nicole Koenigstein como autora y una fecha de publicación que no cuadra, así que no se cita ni autoría ni fecha). Lectura del autor. El sistema alrededor del modelo —lo que percibe, ejecuta, recuerda y mejora— decide la fiabilidad; los artículos de OpenAI y Anthropic de arriba defienden la misma tesis. Vive en `.claude/settings.json` como plano de control y en la memoria revisable.

### Investigación

- **Ruiyao Xu, Chen-Yu Lee, Tomas Pfister y otros seis autores, [_Harness²: Recursive Agent Harnessing for an Open World_](https://arxiv.org/abs/2610.14224)** (arXiv 2610.14224, enviado el 09/10/2026; Northwestern University y Google Cloud AI Research; [código](https://github.com/google-research/harness2) con licencia Apache-2.0). El modelo permanece congelado; lo que mejora son ocho componentes editables que lo rodean (prompt de sistema, guardarraíles, memoria, skills, guía de herramientas, scripts, subagentes y middleware). Cada tarea sigue un ciclo proponer, probar y componer a partir de contrastes de ejecución; después, un «improvement harness» guarda en una biblioteca las lecciones respaldadas por esos contrastes. Con un solo paso el resumen da hasta +11,5 puntos en WorkBuddy-Bench, +4,5 en JobBench y +11,8 puntos en LAB Partial, y la recursión añade unos 3 a 4 puntos más en WorkBuddy. Sí compara, en los mismos bancos de pruebas, con ReasoningBank, Meta-Harness y Harness Scaling: gana en el promedio de WorkBuddy y en JobBench, pero en LAB Partial Meta-Harness lidera con una configuración. Limitaciones que reconoce: el coste crece con el presupuesto, los presupuestos probados son pocos y sin verdad de referencia las señales de ejecución pueden ser ruidosas. El README del código avisa de que no es un producto con soporte oficial de Google y de que el ejecutor tiene acceso de red sin restricciones y Codex corre sin su sandbox, así que no se usa el framework. Aplicado a mano: un cambio en instrucciones o skills se prueba en la siguiente tarea y se conserva solo si mejora. (Las cifras proceden del resumen y de las tablas 1 y 2; no se leyó entero el texto del artículo, solo su primera parte.)

### Qué no se ha adoptado, y por qué

- **Frameworks concretos de agentes:** caducan en meses; se conservan los patrones, no la dependencia.
- **Multiagente por defecto:** solo cuando las tareas son independientes de verdad; si no, añade coste y superficie de fallo.
- **Stacks de terceros instalados enteros sin auditar:** cada plugin mete hooks y permisos en la máquina; se revisa qué mete antes de instalarlo.
- **Fine-tuning por moda:** solo si contexto y recuperación fallan medidos, en ese orden.

### Punto de partida

El repositorio nació en septiembre de 2026 a partir de un curso de desarrollo con IA (BIG school) y de las pruebas en `tools_equip`. Casi todas las piezas se han ido reescribiendo contra las fuentes de arriba y contra lo que fallaba de verdad; el curso queda como origen, no como referencia.

## Historia

El repositorio se empezó en septiembre de 2026 y se perdió sin llegar a subirse. Se rehízo el 08/10/2026 a partir del plan de `tools_equip` (`doc/mejora-proyecto-contexto-agentes.md`), de sus agentes SDD y de los guardarraíles de `primer-equipo-ai`. **Si aparece la versión original** (quizá en `F:\dev` del ordenador de casa), compararla con esta antes de tirarla: puede tener piezas que aquí faltan.
