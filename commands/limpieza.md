---
description: La limpieza del mes. Enseña el código que nadie usa, las excepciones a las normas y las órdenes que ya no existen, lo más antiguo primero. Solo lee; la persona elige qué se quita.
argument-hint: "[ruta] [--descargar]"
---

# /limpieza — lo que sobra, para que decida una persona

Ejecuta desde la raíz del proyecto:

```bash
python "${CLAUDE_PLUGIN_ROOT}/scripts/limpieza.py" $ARGUMENTS
```

1. **Pega la salida tal cual**, en un bloque de código.
2. Si dice «no se ha podido mirar», no lo cuentes como limpio. Si falta `knip` o `vulture`, di qué se descargaría y pregunta antes de instalarlo o de usar `--descargar`.
3. Señala como mucho cinco candidatos y di por qué. Antes, busca cada nombre en todo el repositorio: textos, configuración, plantillas y órdenes también pueden usarlo.
4. **Pregunta cuáles se quitan y espera.** No borres nada por tu cuenta.

## Al quitar lo elegido

- De uno en uno, y pasa las pruebas después de cada uno. Si algo falla, devuélvelo y dilo.
- Si algo solo lo usan sus pruebas, dilo: quitarlo es quitar también esas pruebas, y eso lo aprueba la persona.
- Una excepción sin motivo se arregla o se explica. No le inventes un motivo.

Que nadie lo llame en el código no demuestra que no se use en producción. Si es una ruta, una tarea programada o algo que llaman otros, pide que se miren antes los registros de la aplicación.
