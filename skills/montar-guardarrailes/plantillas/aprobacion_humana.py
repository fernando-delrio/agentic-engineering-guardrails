"""Puerta de aprobación humana: el asistente propone, una persona aprueba y solo entonces se ejecuta.

Plantilla del plugin guardrails: copiar en el código del proyecto. Sirve para cualquier acción de un
agente que cambie algo (enviar, borrar, pagar, escribir en una base). Mientras no haya una puerta como
esta, el asistente solo debe tener herramientas de lectura o la única que el proyecto ya haya validado.

La persona no aprueba «borrar archivos», sino una huella: esa acción con esos parámetros. Si algo cambia
después, o la aprobación caduca, no se ejecuta.
"""

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import count

PENDIENTE = "pendiente"
APROBADA = "aprobada"
RECHAZADA = "rechazada"
EJECUTADA = "ejecutada"
SEGUNDOS_DE_VALIDEZ = 15 * 60


class AccionNoAprobada(Exception):
    """Se intentó ejecutar una acción que ninguna persona ha aprobado."""


class AccionDesconocida(Exception):
    """No existe una acción propuesta con ese identificador."""


@dataclass
class AccionPropuesta:
    identificador: int
    descripcion: str
    parametros: dict
    estado: str = PENDIENTE
    decidida_por: str | None = None
    huella_aprobada: str = ""
    aprobada_en: float = 0.0

    @property
    def huella(self):
        contenido = json.dumps([self.identificador, self.descripcion, self.parametros], sort_keys=True)
        return hashlib.sha256(contenido.encode()).hexdigest()


@dataclass
class PuertaDeAprobacion:
    _acciones: dict = field(default_factory=dict)
    _numeracion: count = field(default_factory=lambda: count(1))
    reloj: Callable[[], float] = time.monotonic

    def proponer(self, descripcion, parametros):
        accion = AccionPropuesta(next(self._numeracion), descripcion, dict(parametros))
        self._acciones[accion.identificador] = accion
        return accion

    def pendientes(self):
        return [a for a in self._acciones.values() if a.estado == PENDIENTE]

    def aprobar(self, identificador, persona, huella_vista):
        accion = self._buscar(identificador)
        if accion.huella != huella_vista:
            raise AccionNoAprobada(f"La acción {identificador} ha cambiado desde que se enseñó")
        self._decidir(identificador, persona, APROBADA)
        accion.huella_aprobada, accion.aprobada_en = huella_vista, self.reloj()
        return accion

    def rechazar(self, identificador, persona):
        return self._decidir(identificador, persona, RECHAZADA)

    def ejecutar(self, identificador, accion_real):
        accion = self._buscar(identificador)
        if accion.estado != APROBADA:
            raise AccionNoAprobada(f"La acción {identificador} está {accion.estado}, no aprobada")
        if accion.huella != accion.huella_aprobada:
            raise AccionNoAprobada(f"La acción {identificador} no es la que se aprobó")
        if self.reloj() - accion.aprobada_en > SEGUNDOS_DE_VALIDEZ:
            raise AccionNoAprobada(f"La aprobación de la acción {identificador} ha caducado")
        resultado = accion_real(**accion.parametros)
        accion.estado = EJECUTADA
        return resultado

    def _buscar(self, identificador):
        if identificador not in self._acciones:
            raise AccionDesconocida(identificador)
        return self._acciones[identificador]

    def _decidir(self, identificador, persona, estado):
        accion = self._buscar(identificador)
        if accion.estado != PENDIENTE:
            raise AccionNoAprobada(f"La acción {identificador} ya está {accion.estado}")
        accion.estado, accion.decidida_por = estado, persona
        return accion
