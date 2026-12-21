"""La puerta de aprobación no deja ejecutar nada que una persona no haya aprobado.

Plantilla del plugin guardrails: copiar en tests/ junto a aprobacion_humana.py y ajustar la importación.
"""

import pytest

from aprobacion_humana import (
    SEGUNDOS_DE_VALIDEZ,
    AccionDesconocida,
    AccionNoAprobada,
    PuertaDeAprobacion,
)


def _borrar(archivo):
    return f"borrado {archivo}"


def test_una_accion_sin_aprobar_no_se_ejecuta():
    puerta = PuertaDeAprobacion()
    accion = puerta.proponer("Borrar un archivo", {"archivo": "a.txt"})

    with pytest.raises(AccionNoAprobada):
        puerta.ejecutar(accion.identificador, _borrar)


def test_una_accion_rechazada_no_se_ejecuta():
    puerta = PuertaDeAprobacion()
    accion = puerta.proponer("Borrar un archivo", {"archivo": "a.txt"})
    puerta.rechazar(accion.identificador, "jefe")

    with pytest.raises(AccionNoAprobada):
        puerta.ejecutar(accion.identificador, _borrar)


def test_una_accion_aprobada_se_ejecuta_una_sola_vez_con_sus_parametros():
    puerta = PuertaDeAprobacion()
    accion = puerta.proponer("Borrar un archivo", {"archivo": "a.txt"})
    puerta.aprobar(accion.identificador, "jefe", accion.huella)

    assert puerta.ejecutar(accion.identificador, _borrar) == "borrado a.txt"
    with pytest.raises(AccionNoAprobada):
        puerta.ejecutar(accion.identificador, _borrar)


def test_quien_aprueba_queda_anotado_y_no_se_puede_decidir_dos_veces():
    puerta = PuertaDeAprobacion()
    accion = puerta.proponer("Borrar un archivo", {"archivo": "a.txt"})
    puerta.aprobar(accion.identificador, "jefe", accion.huella)

    assert accion.decidida_por == "jefe"
    with pytest.raises(AccionNoAprobada):
        puerta.rechazar(accion.identificador, "otro")


def test_cambiar_los_parametros_despues_de_aprobar_impide_ejecutar():
    puerta = PuertaDeAprobacion()
    accion = puerta.proponer("Borrar un archivo", {"archivo": "a.txt"})
    puerta.aprobar(accion.identificador, "jefe", accion.huella)
    accion.parametros["archivo"] = "todo.txt"

    with pytest.raises(AccionNoAprobada, match="no es la que se aprobó"):
        puerta.ejecutar(accion.identificador, _borrar)


def test_no_se_aprueba_algo_distinto_de_lo_que_se_enseno():
    puerta = PuertaDeAprobacion()
    accion = puerta.proponer("Borrar un archivo", {"archivo": "a.txt"})
    huella_vista = accion.huella
    accion.parametros["archivo"] = "todo.txt"

    with pytest.raises(AccionNoAprobada, match="ha cambiado"):
        puerta.aprobar(accion.identificador, "jefe", huella_vista)


def test_una_aprobacion_caducada_no_se_ejecuta():
    ahora = [0.0]
    puerta = PuertaDeAprobacion(reloj=lambda: ahora[0])
    accion = puerta.proponer("Borrar un archivo", {"archivo": "a.txt"})
    puerta.aprobar(accion.identificador, "jefe", accion.huella)
    ahora[0] = SEGUNDOS_DE_VALIDEZ + 1

    with pytest.raises(AccionNoAprobada, match="caducado"):
        puerta.ejecutar(accion.identificador, _borrar)


def test_una_accion_desconocida_falla_con_su_nombre():
    with pytest.raises(AccionDesconocida):
        PuertaDeAprobacion().aprobar(99, "jefe", "huella")
