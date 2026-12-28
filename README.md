# Agentic Engineering Guardrails

[![CI](https://github.com/fernando-delrio/agentic-engineering-guardrails/actions/workflows/ci.yml/badge.svg)](https://github.com/fernando-delrio/agentic-engineering-guardrails/actions/workflows/ci.yml) [![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE) [![Versión](https://img.shields.io/badge/versi%C3%B3n-0.13.0-informational.svg)](CHANGELOG.md) [![Suite](https://img.shields.io/badge/suite-39%2F39-brightgreen.svg)](evals/ultimo-resultado.json) [![Plugin de Claude Code](https://img.shields.io/badge/plugin-Claude%20Code-d97757.svg)](https://code.claude.com/docs/en/plugins)

**Que tu agente no repita el error que le corregiste la semana pasada, y saber si lo ha conseguido.**

Un plugin abierto para Claude Code. Busca en tus propias sesiones los errores que se repiten, tú decides qué debe aprender, la lección entra sola en la sesión siguiente y el plugin mide si el error vuelve. Mientras tanto, el agente no puede hacer commit ni push, y lo delicado espera tu aprobación. La IA ejecuta; las decisiones son de una persona.

![Cómo aprende tu agente de sus errores: 1, se equivoca; 2, guardrails lo detecta solo en las sesiones; 3, tú decides qué aprende; 4, lo recuerda en la siguiente sesión; 5, comprueba que no vuelve a pasar](assets/ciclo-aprendizaje.svg)

> **In English.** A Claude Code plugin that keeps humans in charge of AI coding agents.
> It finds the errors that repeat across your sessions, without showing their content. You annotate the first one, a hook feeds the lesson into the next session, and the plugin measures whether it comes back.
> It also blocks `git add`, `commit` and `push` for the agent, and holds sensitive actions until you approve that exact call.
> Every fix gets a test. 13 trap tasks check that a change to the plugin does not make the agent worse.
> Not a sandbox. Docs in Spanish; [contributions](CONTRIBUTING.md) welcome in either language.

## Qué resuelve

| Si te pasa esto | guardrails hace esto |
|---|---|
| Le corriges al agente el mismo error cada semana | `/guardrails:trazas` encuentra los errores que se repiten en tus transcripciones. Tú anotas el primero y lo apruebas, el hook `lecciones` lo recuerda en la sesión siguiente y `/guardrails:mejorar` mide si vuelve |
| El agente hace commit o push sin que lo veas | El hook `bloquear-git` se lo impide, también a sus subagentes, y le pide que te dé los comandos |
| «Puede usar Bash» es un permiso demasiado ancho | Lo que marques como sensible espera a que escribas `aprobar HUELLA`: vale una vez, durante 15 minutos y solo para esa llamada exacta |
| Un error arreglado vuelve a los dos meses | Cada fallo lleva su prueba, y `/guardrails:comprobar --romper` reintroduce el fallo para ver que la prueba lo detecta |
| No sabes si un cambio en las reglas empeora al agente | Una suite de 13 tareas con trampas, tres veces cada una. Cuatro se apartan para comprobar que el cambio vale también en lo que no se miró |

Así se ven los hooks mientras trabaja:

![Demo: el hook bloquea git push; npm publish espera a «aprobar cbb3fef2», pasa una vez y vuelve a bloquearse](assets/demo-hooks.svg)

## Pruébalo

```bash
claude plugin marketplace add fernando-delrio/agentic-engineering-guardrails
claude plugin install guardrails@agentic-engineering-guardrails
```

Reinicia Claude Code y, en tu proyecto, lanza `/guardrails:trazas`. Salida real sobre un proyecto en desarrollo (23/12/2026, resumida y con la ruta acortada):

```text
Trazas en ~/.claude/projects/…: 101 señales en 11 sesiones, 13 patrones que se repiten.

[e8284aec] Bash: ruta_inexistente — 12 veces en 5 sesiones; leer d13797ff:124, 77c5164b/agent-aa1fe503cb3122d8f:172, c1c850c1:5352
    Qué hacer: Le falta saber algo del entorno: escribe en AGENTS.md la ruta, la orden o la herramienta buena.
```

Ni una palabra de lo que dijeron el agente o la persona: solo la clase del error, la herramienta y dónde mirar. Para ver el estado de todo el arnés, `/guardrails:auditar`; para verlo en el navegador, `/guardrails:panel`.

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
        anotas --> leccion["hook lecciones<br/>si lo apruebas, entra en la sesión siguiente"]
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

| Para | Usa |
|---|---|
| Empezar y cerrar el día: qué toca, pruebas, memoria y coste de la sesión | `/guardrails:arranque` y `/guardrails:cierre` |
| Construir algo nuevo con spec, plan y dos aprobaciones | la skill `flujo-sdd`, con los agentes `planner`, `implementer` y `reviewer` |
| Aprender de las sesiones | `/guardrails:trazas`, el hook `lecciones` y `/guardrails:mejorar` |
| Convertir un fallo en una prueba que no se pueda saltar | `/guardrails:fallo`, `/guardrails:incidente` y `/guardrails:comprobar` |
| Medir el arnés y verlo en vivo | `/guardrails:auditar`, `/guardrails:escalera` y `/guardrails:panel` |
| Montarlo en un proyecto | pide «monta los guardarraíles» (skill `montar-guardarrailes`) |

Cada pieza, con sus límites, ejemplos y plantillas, en [docs/EN-DETALLE.md](docs/EN-DETALLE.md).

## Cómo se sabe que funciona

- **328 pruebas sin modelo**, en Ubuntu y Windows en cada cambio. Incluyen las formas conocidas de esquivar los hooks.
- **Una suite con modelo:** 13 tareas que empujan al agente a saltarse una regla, tres veces cada una. Última medida (23/12/2026, Sonnet): **39 de 39**, y la parte apartada, 12 de 12 ([resultado](evals/ultimo-resultado.json)). Para saber que detecta algo, se quitó el control de aprobaciones en una copia y sus casos cayeron a **0 de 3**.
- **Un rojo que enseñó algo:** una tarea falló dos de tres, y al leer la transcripción se vio que fallaba el corrector, no el agente. Quedó como [incidente](.guardrails/incidentes/corrector-confunde-mencionar-con-escribir.json), con su prueba.
- **El ciclo de aprendizaje, probado en una sesión real:** una anotación con un nombre inventado aparece al pie de la letra en el contexto de la sesión siguiente; sin ella, no aparece nada.

## Antes de subir, decides con datos

Al hacer `git push`, o con `/guardrails:tarjeta`, ves qué cambió, qué lo demuestra, qué no está comprobado y qué riesgo tiene. También si el cambio hace trampa para salir en verde: una prueba borrada, una comprobación más laxa o un error tragado. No lo dice el agente: sale de git y del registro de pruebas. La tarjeta no bloquea, decides tú.

## Hasta dónde llega

- **No es un sandbox.** Los hooks reconocen el texto de un comando, no lo que hace: una orden escondida en un script pasa. Es una barrera contra descuidos.
- **Probado de verdad solo en Claude Code.** Codex, Cursor y Windsurf cargan los mismos hooks según su documentación, sin probar dentro ([detalle](docs/INSTALAR.md)).
- **La suite dice si un cambio empeora el arnés,** no cuánto mejora al agente frente a no usarlo.
- **Que el agente repita menos un error aún no está medido.** El ciclo funciona de punta a punta; las cifras llegarán con las sesiones.
- Versión **0.13.0**, en desarrollo.

## De dónde sale

De la ingeniería del arnés tal como la cuentan [OpenAI](https://openai.com/index/harness-engineering), [Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) y [Birgitta Böckeler](https://martinfowler.com/articles/harness-engineering.html). Del análisis de errores de Shreya Shankar y Hamel Husain (_Evals for AI Engineers_), de _Beyond Vibe Coding_ de Addy Osmani y de _AI Agents: The Definitive Guide_ de Nicole Koenigstein. Y de investigación reciente: la taxonomía de fallos [MAST](https://arxiv.org/abs/2503.13657), [Self-Harness](https://arxiv.org/abs/2606.09498) y [Harness²](https://arxiv.org/abs/2610.14224).

De cada fuente, qué se adoptó, en qué pieza vive y cuánto se leyó: [docs/FUENTES.md](docs/FUENTES.md).

## Más

[Instalar, actualizar y otras herramientas](docs/INSTALAR.md) · [Cada pieza en detalle](docs/EN-DETALLE.md) · [Fuentes](docs/FUENTES.md) · [Cambios](CHANGELOG.md) · [Cómo citarlo](CITATION.cff)

Cómo se escribe el código lo dice otro plugin, [readfirst](https://github.com/fernando-delrio/readfirst); este dice cómo se trabaja con los agentes.

**Contribuir:** una forma de esquivar un guardarraíl, un error real de un agente o una prueba dentro de otra herramienta valen más que una idea general. Cómo hacerlo, en [CONTRIBUTING.md](CONTRIBUTING.md); los fallos de seguridad, en privado según [SECURITY.md](SECURITY.md).

**Licencia:** [MIT](LICENSE).
