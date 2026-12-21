"""El registro de llamadas solo admite lo que su esquema permite y resume bien coste y caché.

Plantilla del plugin guardrails: copiar en tests/ junto a registro_de_llamadas.py y su esquema.
"""

import pytest

from registro_de_llamadas import (
    RegistroInvalido,
    leer_registro,
    registrar_llamada,
    resumir_registro,
)

FILA = {
    "llamada_id": "opaco-1",
    "fecha": "2027-01-04T10:00:00+01:00",
    "version_de_prompt": "v2",
    "modelo": "modelo-de-prueba",
    "resultado": "ok",
    "duracion_ms": 1200,
    "tokens_entrada": 1000,
    "tokens_en_cache": 400,
    "coste": 0.02,
    "moneda": "EUR",
}


def test_una_fila_valida_se_guarda_y_se_lee_igual(tmp_path):
    ruta = tmp_path / "registro.jsonl"

    registrar_llamada(ruta, FILA)

    assert leer_registro(ruta) == [FILA]


def test_una_fila_con_un_dato_personal_se_rechaza(tmp_path):
    with pytest.raises(RegistroInvalido):
        registrar_llamada(tmp_path / "r.jsonl", {**FILA, "telefono": "600000000"})


def test_una_fila_sin_un_campo_obligatorio_se_rechaza(tmp_path):
    sin_modelo = {clave: valor for clave, valor in FILA.items() if clave != "modelo"}

    with pytest.raises(RegistroInvalido):
        registrar_llamada(tmp_path / "r.jsonl", sin_modelo)


def test_un_resultado_desconocido_se_rechaza(tmp_path):
    with pytest.raises(RegistroInvalido):
        registrar_llamada(tmp_path / "r.jsonl", {**FILA, "resultado": "quizas"})


def test_el_resumen_suma_el_coste_y_calcula_la_cache():
    resumen = resumir_registro([FILA, {**FILA, "llamada_id": "opaco-2", "resultado": "error"}])

    assert resumen["llamadas"] == 2
    assert resumen["coste_total"] == pytest.approx(0.04)
    assert resumen["proporcion_en_cache"] == pytest.approx(0.4)
    assert resumen["por_resultado"] == {"error": 1, "ok": 1}


def test_un_registro_vacio_se_resume_sin_fallar():
    assert resumir_registro([]) == {"llamadas": 0}
