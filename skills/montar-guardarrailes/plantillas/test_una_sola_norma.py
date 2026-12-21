"""Las reglas de código viven en un solo sitio y los demás documentos las citan.

Plantilla del plugin guardrails: copiar en tests/. Un AGENTS.md que repite las reglas de la norma de
estilo se queda atrás en cuanto alguien cambia la norma. Ajustar las constantes de arriba al proyecto.
"""

import difflib
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
DOCUMENTO_QUE_CITA = RAIZ / "AGENTS.md"
NORMA = RAIZ / "docs" / "ESTILO.md"
UMBRAL_DE_PARECIDO = 0.6
MINIMO_DE_CARACTERES = 40
ADORNOS_DE_MARKDOWN = re.compile(r"[`*]")
# Viñetas que se parecen a la norma pero son otra regla; escribirlas en minúsculas y sin adornos.
VINETAS_PERMITIDAS = ()


def _vinetas(documento):
    lineas = documento.read_text(encoding="utf-8").splitlines()
    vinetas = [
        ADORNOS_DE_MARKDOWN.sub("", linea[2:]).strip().lower()
        for linea in lineas
        if linea.startswith("- ")
    ]
    return [vineta for vineta in vinetas if len(vineta) >= MINIMO_DE_CARACTERES]


def _parecido(una, otra):
    return difflib.SequenceMatcher(None, una, otra).ratio()


def _repetidas_en_la_norma(vinetas_que_citan, vinetas_de_la_norma):
    repetidas = [
        vineta
        for vineta in vinetas_que_citan
        if any(_parecido(vineta, regla) >= UMBRAL_DE_PARECIDO for regla in vinetas_de_la_norma)
    ]
    return [vineta for vineta in repetidas if not vineta.startswith(VINETAS_PERMITIDAS)]


def test_el_documento_de_reglas_no_repite_la_norma_de_estilo():
    if not NORMA.exists():
        pytest.skip(f"Ajusta NORMA: no existe {NORMA}")

    repetidas = _repetidas_en_la_norma(_vinetas(DOCUMENTO_QUE_CITA), _vinetas(NORMA))

    assert repetidas == [], f"{DOCUMENTO_QUE_CITA.name} repite la norma; cítala en vez de copiarla: {repetidas}"


def test_el_detector_ve_una_regla_copiada():
    norma = ["un modulo de negocio del frontend no importa a otro; lo compartido va a core."]
    copiada = ["un modulo de negocio del frontend no importa a otro; lo compartido va a core."]

    assert _repetidas_en_la_norma(copiada, norma) == copiada
