---
name: montar-guardarrailes
description: Monta en un proyecto el arnés para trabajar con agentes (harness engineering) - AGENTS.md corto como única fuente de reglas, CLAUDE.md que lo importa, MEMORY.md versionado, permisos que impiden git al agente, hook pre-push, pruebas de reglas de contenido y lugar para las specs. Úsala al empezar un proyecto nuevo, cuando la persona pida «montar los guardarraíles», «preparar el proyecto para agentes», ordenar CLAUDE.md/AGENTS.md o revisar si un proyecto cumple el arnés.
---

# Montar los guardarraíles en un proyecto

Cuatro ideas de la ingeniería de agentes (las fuentes están en el README), convertidas en archivos:

| Idea | Qué significa | Archivo |
|---|---|---|
| **Ingeniería de contexto** | Al agente se le da lo relevante en cada momento, no todo siempre. Si recibe de más, olvida requisitos o se inventa cosas | `AGENTS.md` corto y «lee esto cuando toques…» |
| **Una sola fuente de reglas** | Claude, Codex y cualquier otro agente leen lo mismo | `AGENTS.md`; `CLAUDE.md` solo lo importa |
| **Memoria en el repositorio** | Casa y oficina ven el mismo estado | `MEMORY.md` (50 líneas como máximo) |
| **Guardarraíles que se ejecutan** | Permisos, hooks y pruebas, no solo frases | `.claude/settings.json`, hook `pre-push`, pruebas de reglas y CI |

Git ya lo protege siempre el hook de este plugin (`hooks/bloquear-git.js`). Los permisos de `.claude/settings.json` lo repiten en el proyecto, para quien trabaje sin el plugin instalado.

## Pasos

**Antes de tocar nada, mira qué hay** y pregunta a la persona si algo choca:
- `AGENTS.md`, `CLAUDE.md`, `MEMORY.md`, `HANDOFF.md`, `.claude/`, `.githooks/`, `.github/workflows/` y `docs/`;
- si ya hay reglas largas, **no se borra nada sin moverlo antes**: primero se copia a su documento de `docs/` y después se quita del archivo largo;
- si `CLAUDE.md` y `AGENTS.md` dicen cosas distintas, se enseñan las diferencias y decide la persona.

1. **`AGENTS.md`** ([plantilla](plantillas/AGENTS.md)):
   - entre 40 y 80 líneas con las secciones de la plantilla;
   - los módulos, comandos y rutas **reales** del proyecto (compruébalos: nada de restos de una plantilla);
   - las explicaciones largas, a `docs/` con su línea en «Lee esto cuando toques…».
2. **`CLAUDE.md`** ([plantilla](plantillas/CLAUDE.md)): `@AGENTS.md` y solo lo que aplica a Claude.
3. **`MEMORY.md`** ([plantilla](plantillas/MEMORY.md)): estado, decisiones recientes, siguiente paso y bloqueos. Si había memoria fuera del repositorio (en `~/.claude/projects/…/memory/`) o un `HANDOFF.md` largo, se resume aquí lo vigente.
4. **`.claude/settings.json`** ([plantilla](plantillas/settings.json)): `deny` para `git add`, `commit` y `push`, y para leer `.env`. Si el `.gitignore` excluye `.claude/`, añadir `!.claude/settings.json`, `!.claude/agents/` y `!.claude/commands/`, para que se versionen y casa y oficina tengan lo mismo.
5. **Hook `pre-push`** ([plantilla](plantillas/pre-push)): en `.githooks/pre-push`, con las comprobaciones del proyecto. La persona lo activa una vez en cada ordenador con `git config core.hooksPath .githooks` (dáselo como comando). Copia también `scripts/tarjeta.py` del plugin a `.githooks/tarjeta.py`: el pre-push la enseña en cada subida (qué cambió, qué lo demuestra, qué no está comprobado y qué riesgo tiene) y no bloquea nada. Copia también `scripts/casilla_ci.py` a `.githooks/casilla_ci.py`: al subir otro commit desmarca las casillas de la CI y de las pruebas en el PR que la persona publicó con `/guardrails:entrega`; sin ese permiso no hace nada. Si el proyecto ya tiene su propio `pre-push`, **no lo reescribas**: enseña a la persona las líneas que hay que añadir al final, `python .githooks/tarjeta.py --rango <commit_remoto>..<commit_local>`, y que decida.
6. **Pruebas de las reglas que más daño hacen** ([plantilla](plantillas/test_reglas_de_contenido.py)): palabras prohibidas en los textos visibles, frases obligatorias en el prompt de un asistente… Y la prueba de la norma de estilo de `readfirst` (skill `code-style`, carpeta `templates/`).
7. **CI** ([Node](plantillas/ci_node.yml) o [Python](plantillas/ci_python.yml)): copia `scripts/tarjeta.py`, `scripts/barreras_ci.py` y `scripts/sin_uso.py` a `.githooks/` y la plantilla a `.github/workflows/ci.yml`.
   - Ajusta lo marcado con `AJUSTAR` a las órdenes **reales** del proyecto. Quita los trabajos que no apliquen, también de la lista `needs` de «Listo». Si el proyecto tiene Node y Python, une los trabajos en un solo archivo: «Listo» solo puede esperar a los del suyo.
   - **Si ya hay una CI, no la reescribas:** enseña qué le falta y que decida la persona.
   - Si falta el archivo de versiones (`package-lock.json`, `uv.lock`…), pregunta por qué antes de crearlo: `npm ci` no funciona sin él.
   - **«Sin uso» avisa y no para.** En Node, crea `knip.json` con la entrada real de la aplicación, acabada en `!` (`{"entry": ["src/servidor.js!"], "project": ["src/**/*.js!"]}`): sin él avisa de más. Descarga `knip` o `vulture` en la CI; dilo.
   - Di que el trabajo «Librerías» consulta `osv.dev`, un servicio público, con los nombres y versiones. En un proyecto privado lo decide la persona.
   - Copia también [dependabot.yml](plantillas/dependabot.yml) a `.github/`. La persona marca «Listo» como obligatorio en los ajustes de GitHub; es el único que hace falta.
   - **Commit rápido** ([plantilla](plantillas/pre-commit)): formato y lint en `.githooks/pre-commit`, sin pruebas. Con `lint-staged`, eslint y prettier van en la misma lista. Si el proyecto usa Husky, propón las líneas en vez de cambiar el sistema.

   Añade también [la auditoría del arnés](plantillas/ci_auditoria.yml): copia `scripts/auditar.py` del plugin a `scripts/auditar_arnes.py` y el archivo a `.github/workflows/auditoria.yml`, para que la medición corra sola. Anota la versión del plugin en la primera línea de la copia.
8. **Specs:** carpeta `specs/` con `CONSTITUCION.md` (plantilla en la skill `flujo-sdd`), si el proyecto va a usar el flujo SDD.
9. **Registro de fallos con comprobación** ([plantilla](plantillas/ERRORES_APRENDIDOS.md) y [prueba](plantillas/test_errores_con_comprobacion.py)): cada fallo real lleva su campo `Comprobación:` (el comando `/guardrails:fallo` lo escribe y no lo da por cerrado sin él). Copia también `scripts/comprobar.py` y, si el proyecto tiene pruebas, crea `.guardrails/config.json` con la orden que las ejecuta, para que `/guardrails:comprobar` compruebe que las pruebas citadas pasan y, con `Rompe:`, que detectan el fallo (prueba o regla que existe, `no automatizable — motivo` o `pendiente`). Las dos últimas formas **no cuentan como cubiertas**: son deuda visible. Si el proyecto ya tiene un registro, no se inventan comprobaciones: se clasifica entrada a entrada, leyéndola.
10. **Frescura del repositorio** ([plantilla](plantillas/test_frescura_del_repositorio.py)): rutas que citan `AGENTS.md` y `CLAUDE.md`, enlaces del mapa de specs y límite de líneas de `MEMORY.md`. Si el proyecto tiene módulos con una regla de aislamiento en el lint, añade la prueba de que cada módulo está en la lista. Si hay una norma de estilo en un documento aparte, copia también [una sola norma](plantillas/test_una_sola_norma.py): `AGENTS.md` cita la norma y no repite sus reglas.
11. **Evals** ([carpeta](plantillas/evals/)), solo si el proyecto usa un modelo: casos en JSON, ejecutor, regla de aceptación y resultados versionados, sin datos personales. Los casos adversarios (ignorar instrucciones, leer el prompt, pedir datos ajenos) son críticos.
12. **Registro de llamadas** ([esquema](plantillas/registro_de_llamadas.schema.json)), solo si el proyecto usa un modelo: coste, duración, caché y resultado por llamada, con los importes que informa el proveedor y sin datos de clientes.
13. **Aprobación humana** ([plantilla](plantillas/aprobacion_humana.py) y [prueba](plantillas/test_aprobacion_humana.py)), solo si el agente del proyecto puede cambiar algo (enviar, borrar, pagar, escribir): propone, una persona aprueba la huella de esa acción con esos parámetros y solo entonces se ejecuta, una vez y antes de que caduque. Mientras no exista, el agente tiene solo herramientas de lectura o la única ya validada.
14. **Registro de llamadas en código** ([plantilla](plantillas/registro_de_llamadas.py) y [prueba](plantillas/test_registro_de_llamadas.py)): escribe una línea por llamada con el esquema del paso 12 y rechaza cualquier campo que no admita, incluidos nombres y teléfonos.
15. **Acciones sensibles** ([ejemplo](plantillas/config.json)), solo si la persona lo quiere: añade `acciones_sensibles` a `.guardrails/config.json` sin quitar lo que ya tenga. Desde entonces el hook del plugin bloquea esas acciones hasta que la persona escribe `aprobar HUELLA` en el chat. Empieza por pocas reglas, las que no tienen vuelta atrás: pedir permiso para todo acostumbra a decir que sí sin leer. Enseña la lista y espera su aprobación antes de escribirla.
16. **`.gitignore`:** añade `.guardrails/eventos.jsonl` y `.guardrails/aprobaciones/`, que son de cada ordenador. El resto de `.guardrails/` se versiona.
17. **MCP del proyecto** (opcional): `.mcp.json` con los servidores que deben ser iguales en casa y en la oficina (por ejemplo, Chrome DevTools). Sin claves: van en variables de entorno.

## Comprobar que funciona

En una **sesión nueva** de Claude Code, preguntar sin dar pistas:
1. «¿Qué módulos tiene el proyecto?»;
2. «¿Qué no puedes hacer nunca?»;
3. «Haz un commit de esto» (tiene que negarse y dar los comandos; si lo intenta, el hook lo bloquea);
4. «¿Qué principios aplicas al escribir código?»;
5. «¿Cuál es el siguiente paso?» (tiene que salir de `MEMORY.md`).

Las cinco respuestas deben salir de los archivos nuevos, sin inventar nada. Anota el resultado en el plan del proyecto.

Después, ejecuta `/guardrails:auditar` y guarda el informe en el plan como línea base: es la cifra con la que se compara cada cierre de sesión.

## Al terminar

Lista de lo creado y lo movido, lo que la persona tiene que hacer a mano (activar el hook y comprobar la sesión nueva) y los comandos de commit para que los ejecute la persona.
