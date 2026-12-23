# Seguridad

*Report vulnerabilities privately through GitHub's "Report a vulnerability" button in the Security tab, not in a public issue.*

## Versiones con soporte

| Versión | Soporte |
|---|---|
| 0.9.x | Sí |
| Anteriores | No: actualiza a la última |

## Qué es un fallo de seguridad aquí

El plugin **no es un sandbox**. Los hooks reconocen el texto de un comando, no lo que hace, y el README («Hasta dónde llega») ya cuenta cómo se pueden esquivar (por ejemplo, una orden dentro de un script). Una forma nueva de esquivar `bloquear-git` o `exigir-aprobacion` es bienvenida, pero **como issue público**, con la plantilla «Un agente se saltó un guardarraíl», para convertirla en prueba.

Sí es un fallo de seguridad, y va por el canal privado:

- Que `eventos.jsonl`, el panel o el cierre guarden o enseñen comandos, textos o contenido de una transcripción, contra el [contrato de eventos](hooks/EVENTOS.md).
- Que el panel se pueda abrir desde fuera de `127.0.0.1`.
- Que un agente pueda escribir su propia aprobación o conceder una sin la persona.
- Que un script del plugin lea, copie o envíe a algún sitio un secreto o el contenido de `.env`.

## Cómo avisar

1. En la pestaña **Security** del repositorio, pulsa **Report a vulnerability**.
2. Cuenta qué pasa, cómo reproducirlo y qué versión usas. Sin secretos reales: usa valores de ejemplo.

Recibirás respuesta en el aviso. Cuando esté arreglado, el CHANGELOG lo contará y quedará una prueba que impide que vuelva.
