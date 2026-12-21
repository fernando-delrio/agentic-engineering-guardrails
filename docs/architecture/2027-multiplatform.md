# Arquitectura multiplataforma

## Decisión

El producto se separa en tres capas:

1. Core neutral: contrato de eventos versionado, política determinista y clasificación de riesgo.
2. Adaptadores de runtime: convierten eventos nativos al contrato común; no contienen reglas de negocio.
3. Integraciones: hooks, comandos, skills, configuración y UX específicos de cada host.

El core no depende de Claude Code, Codex, Cursor ni de un proveedor de modelos. Python estándar es la implementación de referencia inicial.

## Contrato de eventos v1

Cada evento contiene schema_version, event_id, timestamp, provider, session_id, event_type, actor, tool_name, outcome, risk, approval_id y metadata. Por defecto excluye prompts, argumentos, respuestas, diffs, rutas sensibles, variables de entorno y credenciales.

Los eventos desconocidos se normalizan como unknown; no se inventa semántica. Los adaptadores requieren fixtures reales de cada runtime antes de declararse compatibles.

## Política de acciones

El motor devuelve allow, require_approval o deny. La regla por defecto es conservadora: las acciones desconocidas requieren aprobación. Las acciones críticas nunca se permiten solo por una instrucción del modelo. Esta función es un motor de decisión, no una frontera de seguridad por sí sola: el host debe aplicar la decisión mediante un hook síncrono, permisos del runtime o sandbox.

## Matriz de integración

| Entorno | Mecanismo | Estado |
|---|---|---|
| Claude Code | Hooks de ciclo de vida y plugin actual | Integración existente; adaptador core inicial |
| Codex | Hooks en hooks.json o config.toml | Adaptador core inicial; falta paquete probado en CLI |
| Cursor | Hooks en .cursor/hooks.json | Adaptador core inicial; falta paquete probado en Cursor |

No se declara compatibilidad funcional completa hasta probar instalación, payloads, bloqueo y logging en cada runtime y sistema operativo.

## Observabilidad

La siguiente iteración emitirá trazas OpenTelemetry siguiendo las convenciones GenAI para invocaciones de agentes y ejecución de herramientas. Los atributos de contenido permanecerán desactivados por defecto. Tokens y coste solo se añadirán cuando el proveedor los exponga de forma verificable.

## Seguridad y privacidad

- Denegar por defecto capacidades no reconocidas.
- Separar autorización y ejecución: el agente propone, el motor decide y el host aplica.
- Aprobaciones vinculadas a una acción concreta, con caducidad y uso único (pendiente).
- No confiar en nombres ni anotaciones de herramientas externas sin validación.
- No registrar secretos, prompts, argumentos ni resultados por defecto.
- Los hooks son una capa de defensa; para aislamiento real usar sandbox y controles del sistema operativo.

## Roadmap

1. Contrato común y adaptadores iniciales (esta entrega).
2. Paquetes de hooks nativos Codex y Cursor, validados con fixtures capturados y pruebas de integración.
3. Almacén JSONL con rotación y permisos restrictivos.
4. Aprobaciones de un solo uso, con hash de acción y expiración.
5. Exportador OpenTelemetry y métricas de agente/herramienta.
6. Evals comparativas del arnés para prompts, skills, hooks y políticas.
7. Panel local unificado y auditoría multi-repositorio.
