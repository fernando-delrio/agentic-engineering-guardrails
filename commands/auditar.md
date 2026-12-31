---
description: Audita el repositorio contra el arnés (documentos base, permisos, memoria, rutas, pruebas que nadie lanza, mapa de specs, fallos con comprobación, evals con sus resultados y reglas repetidas) y da un informe. No cambia nada.
argument-hint: "[ruta del repositorio, por defecto el actual]"
---

# /auditar — medir si el arnés está al día

Solo lee. Sirve para saber, con cifras y sin fiarse de la sensación, si el proyecto sigue cumpliendo lo que dice. Ruta a auditar: $ARGUMENTS

## Qué hacer

1. Ejecuta el auditor del plugin sobre el repositorio:
   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/scripts/auditar.py" $ARGUMENTS
   ```
   Con `--guardar` añade la medición a `.guardrails/historial.jsonl` y dice si mejora o empeora; con `--json` imprime los controles como JSON.
   Si `CLAUDE_PLUGIN_ROOT` no está definida, usa la ruta de `scripts/auditar.py` dentro de la carpeta del plugin.
2. No corrijas nada por tu cuenta. Explica el informe.

## Qué responder

- **Tabla** con cada control y su estado (`ok`, `aviso`, `fallo`, `n/a`).
- **Fallos aprendidos con comprobación:** di cuántos hay de cada tipo (`con_comprobacion`, `no_automatizable`, `pendiente`, `sin_campo`, `ruta_rota`). Los `no_automatizable` y los `pendiente` no cuentan como cubiertos: son deuda visible, con su motivo.
- **Pruebas que nadie lanza:** existen, pero ni la CI ni el pre-push las ejecutan, así que no paran nada. Para cada una, propón que se lance sola o que se apunte en `.guardrails/config.json` con su motivo. Lo decide la persona: puede necesitar una base de datos o un navegador.
  ```json
  { "solo_a_mano": { "scripts/navegador_flujos.py": "necesita Chrome y PostgreSQL" } }
  ```
  Vale un archivo o una carpeta. Si dice «no se ha podido saber», no lo cuentes como bueno ni como malo: mira tú la orden que nombra.
- **Lo más urgente:** el control que falla y la corrección concreta, sin aplicarla.
- Si algún fallo cambia reglas del proyecto (`AGENTS.md`, `CLAUDE.md`), pide la aprobación a la persona antes de tocarlo.
