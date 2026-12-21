# Cambios

## 0.4.0 — 21/12/2026

Primeras tres ideas de `ESTUDIO_DE_FUTURO.md`, las baratas: que la medición corra sola, que se vea la tendencia y que un fallo no se cierre sin comprobación.

- **`/guardrails:fallo`:** escribe la entrada de `ERRORES_APRENDIDOS.md` y no la da por cerrada hasta que `Comprobación:` esté rellena, con la prueba vista fallar sin el arreglo.
- **Historial y tendencia:** `auditar.py --guardar` añade una línea a `.guardrails/historial.jsonl` (fecha, cuentas y estado de cada control) y dice si mejora, empeora o sigue igual. `--json` imprime los controles como JSON. `/guardrails:cierre` lo usa.
- **Auditoría en la CI:** plantilla `ci_auditoria.yml` y paso 7 de `montar-guardarrailes`: el script viaja con el proyecto (solo biblioteca estándar) y la CI falla si un control falla.
- Probado: 24 pruebas del auditor, 11 de las plantillas y `claude plugin validate`.

## 0.3.0 — 21/12/2026

Cierra el estudio de la forma de trabajar: el arnés ya no solo se monta, también se mide y cubre lo que hace falta cuando hay un modelo.

- **`/guardrails:auditar` con 11 controles:** añade **Reglas repetidas** (aviso si `AGENTS.md` copia viñetas de un documento de norma de `docs/` en vez de citarlo) y **Resultados de evals** (aviso si hay casos sin ninguna ejecución guardada; fallo si el último resultado no está aceptado).
- **Aprobación humana:** plantilla `aprobacion_humana.py` con su prueba. El agente propone, una persona aprueba o rechaza y solo una acción aprobada se ejecuta, una sola vez.
- **Registro de llamadas en código:** plantilla `registro_de_llamadas.py` con su prueba. Una línea JSON por llamada, rechaza campos que el esquema no admite (nombres, teléfonos) y resume coste, duración y caché.
- **`montar-guardarrailes`:** pasos 13 y 14 para las dos plantillas; el MCP pasa al 15.
- Probado: 11 pruebas de las plantillas nuevas en un proyecto temporal, 20 del auditor y `claude plugin validate`.

## 0.2.1 — 21/12/2026

- **Una sola norma:** plantilla `test_una_sola_norma.py`. Falla si `AGENTS.md` repite viñetas de la norma de estilo en vez de citarla, con una lista de excepciones para reglas distintas que se parecen. Probada antes en la tienda: dio 4 reglas repetidas en el `AGENTS.md` anterior y 0 en el nuevo.
- **`montar-guardarrailes`:** el paso 10 enlaza la plantilla.

## 0.2.0 — 21/12/2026

Sale de aplicar el arnés al proyecto de la tienda y medirlo: de 33 fallos aprendidos, solo 11 nombraban una comprobación automática. Lo que faltaba era la capa que convierte cada fallo real en una comprobación.

- **`/guardrails:auditar`** y `scripts/auditar.py`: informe de nueve controles (documentos base, una sola fuente de reglas, memoria, permisos, pre-push, rutas citadas, mapa de specs, fallos con comprobación y evals). Solo lee, sin dependencias; sale con 1 si algo falla.
- **Fallos con comprobación:** plantilla `ERRORES_APRENDIDOS.md` con el campo obligatorio `Comprobación:` y la prueba `test_errores_con_comprobacion.py`. El informe separa cubiertos, `no automatizable` (con motivo), `pendiente` y sin campo, para que la deuda no se maquille.
- **Frescura del repositorio:** plantilla `test_frescura_del_repositorio.py` (rutas citadas, enlaces del mapa de specs, límite de `MEMORY.md`).
- **Evals:** carpeta `plantillas/evals/` con ejecutor, casos JSON, regla de aceptación y resultados versionados.
- **Registro de llamadas:** esquema JSON con coste, duración, caché y aprobación, sin datos personales.
- **`/guardrails:cierre`:** pasos nuevos para anotar la comprobación de cada fallo arreglado, la puerta de comprensión (leer el diff, contarlo en dos frases y decir qué prueba fallaría) y medir con `/auditar`.
- **`montar-guardarrailes`:** pasos 9 a 12 para las piezas nuevas y línea base con `/auditar`.

## 0.1.0

Hook `bloquear-git`, comandos `/arranque` y `/cierre`, skill `flujo-sdd` con agentes `planner`, `implementer` y `reviewer`, y plantillas del arnés.
