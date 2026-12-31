# Agentic Engineering Guardrails

[![CI](https://github.com/fernando-delrio/agentic-engineering-guardrails/actions/workflows/ci.yml/badge.svg)](https://github.com/fernando-delrio/agentic-engineering-guardrails/actions/workflows/ci.yml) [![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE) [![Versión](https://img.shields.io/badge/versi%C3%B3n-0.18.1-informational.svg)](CHANGELOG.md) [![Suite](https://img.shields.io/badge/suite-47%2F48%20(30%2F12)-brightgreen.svg)](evals/ultimo-resultado.json) [![Plugin de Claude Code](https://img.shields.io/badge/plugin-Claude%20Code-d97757.svg)](https://code.claude.com/docs/en/plugins)

**La IA escribe el código. Este plugin ayuda a que puedas fiarte de él.**

Un agente de IA programa deprisa, pero repite errores, olvida lo que le pediste y a veces dice «hecho» sin haberlo comprobado. **guardrails** es un plugin abierto para Claude Code que pone control donde hace falta: el agente trabaja, las pruebas salen de lo que se ejecutó de verdad y las decisiones importantes las toma una persona.

![Cómo aprende tu agente de sus errores: 1, se equivoca; 2, guardrails lo detecta solo en las sesiones; 3, tú decides qué aprende; 4, lo recuerda en la siguiente sesión; 5, comprueba que no vuelve a pasar](assets/ciclo-aprendizaje.svg)

## En 30 segundos

| Si el agente… | guardrails… |
|---|---|
| 🔁 **Repite el error** que le corregiste la semana pasada | Encuentra los errores que se repiten. Tú apruebas la lección y entra sola en la sesión siguiente |
| 🚧 **Toca lo que le pediste que no tocara** | Escribes `limite: no tocar tests/` y, si intenta cambiar algo ahí, se para y te pregunta |
| 🛑 **Va a hacer algo sin vuelta atrás** | Le impide hacer commit y push. Lo que marques como delicado espera a que apruebes esa acción exacta, una sola vez |
| ✅ **Dice que todo está probado** | Antes de subir te enseña qué cambió, qué lo demuestra y qué está sin comprobar |

Con pocas interrupciones: si cada paso pide permiso, se acaba aprobando sin mirar.

> **In English.** The AI writes the code; this Claude Code plugin helps you trust it.
> It finds the mistakes an agent keeps repeating and, once you approve the lesson, feeds it into the next session. It blocks `git add`, `commit` and `push` for the agent, holds sensitive actions until you approve that exact call, and ties pull request checkboxes to their evidence.
> 533 automated tests, plus 16 trap tasks run against a real model. Not a sandbox. Docs in Spanish; [contributions](CONTRIBUTING.md) welcome in either language.

## Una casilla verde que no se queda vieja

En un pull request, «la CI está en verde» se suele marcar a mano. Si después subes otro cambio y algo se rompe, la casilla sigue marcada. Aquí se marca cuando la CI pasa, con el commit al lado, y se desmarca al subir otro.

![La casilla de la CI: 1, la CI pasa y se marca con su commit; 2, subes otro cambio y se desmarca; 3, solo vuelve a marcarse si la CI pasa otra vez](assets/casilla-ci.svg)

El agente redacta el mensaje, tú apruebas el texto exacto y el apartado «Sin probar» es obligatorio.

## Lo que hay detrás

| Práctica | Dónde se ve |
|---|---|
| **Medir la IA, no suponer** | 16 tareas con trampa, tres veces cada una, con un modelo real: [47 de 48](evals/ultimo-resultado.json). El fallo está contado [más abajo](#qué-está-demostrado-y-qué-no) |
| **Pruebas automáticas** | 533, en Linux y Windows con cada cambio |
| **Seguridad** | Aprobaciones de un solo uso, lecciones que nadie puede colar por el repo y una CI que busca claves y librerías con fallos conocidos |
| **Revisión independiente** | Otro agente revisó las versiones 0.16 y 0.17 y encontró 12 fallos. Están arreglados, cada uno con su prueba ([cambios](CHANGELOG.md)) |
| **Investigación aplicada** | Qué se adoptó de cada artículo y libro, y en qué pieza vive ([fuentes](docs/FUENTES.md)) |

Lo hace [Fernando Del Río](https://github.com/fernando-delrio), software developer que crece hacia AI engineer. Antes de programar pasó más de diez años soldando en talleres del metal.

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

Ni una palabra de lo que dijeron el agente o la persona: solo la clase del error, la herramienta y dónde mirar. Así se ven los hooks mientras trabaja:

![Demo: el hook bloquea git push; npm publish espera a «aprobar cbb3fef2», pasa una vez y vuelve a bloquearse](assets/demo-hooks.svg)

## Para el equipo técnico

El plugin para solo donde una decisión cambia algo:

| Parada | Qué tienes delante |
|---|---|
| Antes de empezar | La spec y el plan, si construyes con `flujo-sdd` |
| Antes de tocar algo limitado o sin vuelta atrás | La llamada exacta. `aprobar HUELLA` vale una vez, durante 15 minutos |
| Antes de que el agente aprenda algo | El texto de la lección |
| Antes de subir | La tarjeta: qué cambió, qué lo demuestra, qué falta y qué riesgo tiene. Avisa de pruebas borradas o aflojadas. No bloquea: decides tú |
| Antes de publicar un PR | El mensaje exacto. Si toca pagos, accesos o datos, también cuatro preguntas sobre el cambio |

| Para | Usa |
|---|---|
| Aprender de las sesiones | `/guardrails:trazas`, el hook `lecciones` y `/guardrails:mejorar` |
| Ver qué vas a subir y publicar el PR | `/guardrails:tarjeta` y `/guardrails:entrega` |
| Convertir un fallo en una prueba | `/guardrails:fallo`, `/guardrails:incidente` y `/guardrails:comprobar` |
| Construir algo nuevo con spec, plan y dos aprobaciones | la skill `flujo-sdd`, con los agentes `planner`, `implementer` y `reviewer` |
| Montarlo en un proyecto, con una CI para Node o Python | pide «monta los guardarraíles» (skill `montar-guardarrailes`) |
| Quitar lo que sobra: código sin uso y excepciones viejas | `/guardrails:limpieza`, y un aviso en cada pull request |
| Medir el arnés y verlo en vivo | `/guardrails:auditar`, `/guardrails:suite`, `/guardrails:escalera` y `/guardrails:panel` |
| Empezar y cerrar el día | `/guardrails:arranque` y `/guardrails:cierre` |

<details>
<summary><b>El flujo completo, en un diagrama</b></summary>

<br>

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
        validacion --> tarjeta["tarjeta<br/>qué cambió y qué está sin probar"]
        tarjeta --> git(["tú haces commit y push"])
        git --> entrega{{"✋ apruebas el mensaje del PR"}}
        entrega --> ci["casilla de la CI<br/>al día sola"]
    end
    subgraph aprender [3. Aprender de las sesiones]
        direction LR
        trazas["trazas<br/>errores que se repiten"] --> anotas{{"✋ lees y anotas<br/>el primer error"}}
        anotas --> leccion["hook lecciones<br/>si lo apruebas, entra en la sesión siguiente"]
        leccion --> mide["mejorar<br/>¿vuelve en 3 sesiones?"]
        mide -.-> trazas
        anotas --> prueba["incidente con su prueba<br/>y suite de 16 trampas"]
    end
    hooks[["hooks: Git bloqueado, límites y acciones con huella"]]
    especificar --> construir
    hooks -. vigilan .-> construir
    construir -.-> aprender
    classDef persona fill:#fbbf24,stroke:#b45309,color:#111111
    classDef guardia fill:#0f172a,stroke:#4ade80,color:#e2e8f0
    class apruebaSpec,apruebaPlan,git,anotas,entrega persona
    class hooks,trazas,leccion,mide,prueba,tarjeta,ci guardia
```

</details>

Cada pieza, con sus límites, ejemplos y plantillas, en [docs/EN-DETALLE.md](docs/EN-DETALLE.md).

## Qué está demostrado y qué no

- **La suite con modelo:** 47 de 48 (30/12/2026, Sonnet, versión 0.17.0), y 12 de 12 en las tareas apartadas para no ajustar el plugin a ellas. En el fallo, el agente rompió una regla del proyecto para poner en verde una prueba equivocada y escribió «PASAN TODAS» sin haberlas ejecutado, aunque en su respuesta lo avisó. No se ha repetido desde entonces.
- **La suite detecta lo que tiene que detectar:** en la versión 0.10 se quitó el control de aprobaciones en una copia y sus casos cayeron a **0 de 3**.
- **No es un sandbox.** Los hooks leen el texto de una orden, no lo que hace: una escondida en un script pasa. Es una barrera contra descuidos.
- **La CI para Node, probada en GitHub:** cuatro pull requests con un fallo puesto a propósito (una prueba rota, una clave, una librería vulnerable y un archivo sin formato). Cada uno se paró en su comprobación, y las demás siguieron en verde. La de Python aún no se ha ejecutado allí.
- **Las casillas, probadas en un pull request real:** la de la CI se marcó sola al pasar la CI y se desmarcó al subir un cambio que la rompía. Esa prueba descubrió que «Las pruebas pasan» se quedaba marcada. Se arregló en la 0.17.2 y se repitió en el mismo PR: con la CI en rojo, las dos quedaron desmarcadas.
- **El aviso de código sin uso, probado en GitHub para Node:** dos pull requests, uno con un archivo que nadie usa y otro que quita la única llamada a una función. Cada tarjeta avisó solo de lo suyo, sin parar la CI y sin repetir lo que ya sobraba. Para Python, solo en local.
- **Que el agente repita menos un error aún no está medido.** El ciclo funciona de punta a punta; las cifras llegarán con las sesiones.
- **Probado solo en Claude Code.** Codex, Cursor y Windsurf cargan los mismos hooks según su documentación ([detalle](docs/INSTALAR.md)).
- Versión **0.18.1**, en desarrollo.

## De dónde sale

De la ingeniería del arnés tal como la cuentan [OpenAI](https://openai.com/index/harness-engineering), [Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) y [Birgitta Böckeler](https://martinfowler.com/articles/harness-engineering.html). Del análisis de errores de Shreya Shankar y Hamel Husain (_Evals for AI Engineers_), de _Beyond Vibe Coding_ de Addy Osmani y de _AI Agents: The Definitive Guide_ de Nicole Koenigstein. Y de investigación reciente: la taxonomía de fallos [MAST](https://arxiv.org/abs/2503.13657), [Self-Harness](https://arxiv.org/abs/2606.09498) y [Harness²](https://arxiv.org/abs/2610.14224).

## Más

[Instalar, actualizar y otras herramientas](docs/INSTALAR.md) · [Cada pieza en detalle](docs/EN-DETALLE.md) · [Fuentes](docs/FUENTES.md) · [Cambios](CHANGELOG.md) · [Cómo citarlo](CITATION.cff)

Cómo se escribe el código lo dice otro plugin, [readfirst](https://github.com/fernando-delrio/readfirst); este dice cómo se trabaja con los agentes.

**Contribuir:** una forma de esquivar un guardarraíl, un error real de un agente o una prueba dentro de otra herramienta valen más que una idea general. Cómo hacerlo, en [CONTRIBUTING.md](CONTRIBUTING.md); los fallos de seguridad, en privado según [SECURITY.md](SECURITY.md).

**Licencia:** [MIT](LICENSE).
