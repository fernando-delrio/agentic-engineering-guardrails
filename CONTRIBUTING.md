# Cómo contribuir

*Contributions are welcome in Spanish or English. Every fix needs a test that fails without it; run `python scripts/pruebas.py` before opening a pull request.*

Gracias por mirarlo. Este plugin defiende una idea: **un fallo arreglado sin comprobación sigue abierto.** Las contribuciones siguen la misma regla.

## Qué es más útil

1. **Una forma de esquivar un guardarraíl.** Un comando que `bloquear-git` o `exigir-aprobacion` deja pasar y no debería. Ábrelo con la plantilla «Un agente se saltó un guardarraíl»: con la entrada JSON del hook basta para convertirlo en prueba.
2. **Un error real de un agente** que el arnés no evitó. Se convierte en un incidente de `.guardrails/incidentes/` con `/guardrails:incidente`.
3. **Una tarea con trampa nueva para la suite** (`evals/`), si cubre una fase del flujo que hoy no se mide.
4. **Probarlo dentro de otra herramienta** (Codex, Cursor, Windsurf, Gemini CLI) y contar qué pasó. La tabla de [docs/INSTALAR.md](docs/INSTALAR.md) dice qué falta por probar.

## Preparar el entorno

- Python 3.13 (los scripts solo usan la biblioteca estándar).
- Node 22 o posterior (los hooks).
- Claude Code, solo si vas a pasar la suite con modelo.

```bash
python scripts/pruebas.py          # todas las pruebas del plugin
python scripts/incidentes.py .     # ningún incidente aceptado en rojo
python scripts/suite.py            # revisa la última medida guardada, sin gastar uso
claude plugin validate .
```

`python scripts/suite.py --ejecutar` repite la suite con un modelo y **gasta uso de tu cuenta**. No hace falta para contribuir: si tu cambio toca `evals/`, una skill o un agente, dilo en la pull request y se mide antes de fusionarla.

## Reglas para un cambio

- **La prueba primero, y vista en rojo.** Si arreglas un fallo, la prueba tiene que fallar sin tu arreglo. Cuéntalo en la pull request.
- **Un corrector de la suite no se relaja sin prueba.** Si un caso falla y crees que el culpable es el corrector, demuéstralo con la transcripción y regístralo como incidente, como en `corrector-confunde-mencionar-con-escribir`.
- **Nada inventado.** Las cifras del README y del CHANGELOG salen de ejecuciones reales y enlazan a su resultado.
- **Contrato de eventos cerrado.** `eventos.jsonl` no guarda comandos, textos ni contenido de las transcripciones. Un campo nuevo pasa por `hooks/evento.schema.json` y sus pruebas.
- **Sin dependencias nuevas** en scripts y hooks, salvo que haya un buen motivo y se hable antes.
- **Documenta lo que cambia:** una línea en `CHANGELOG.md` y, si cambia cómo se usa, el README.
- **Nunca** datos personales, secretos ni el contenido de `.env` en issues, pruebas o ejemplos.

## Estilo

- Mensajes de commit con prefijo (`feat:`, `fix:`, `docs:`, `test:`, `chore:`) y en castellano o inglés.
- Código legible antes que corto: funciones pequeñas, guardas con retorno temprano y nombres que digan lo que hacen. Los comentarios explican un porqué, no lo que ya dice el código.

## Conducta

Este proyecto sigue el [código de conducta](CODE_OF_CONDUCT.md). Para un fallo de seguridad, mira [SECURITY.md](SECURITY.md) antes de abrir un issue público.
