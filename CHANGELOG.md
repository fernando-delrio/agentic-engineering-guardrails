# Cambios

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
