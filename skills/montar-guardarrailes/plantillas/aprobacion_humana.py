"""Puerta de aprobación humana: el asistente propone, una persona aprueba y solo entonces se ejecuta.

Plantilla del plugin guardrails: copiar en el código del proyecto. Sirve para cualquier acción de un
agente que cambie algo (enviar, borrar, pagar, escribir en una base). Mientras no haya una puerta como
esta, el asistente solo debe tener herramientas de lectura o la única que el proyecto ya haya validado.
"""

from dataclasses import dataclass, field
from itertools import count

PENDIENTE = "pendiente"
APROBADA = "aprobada"
RECHAZADA = "rechazada"
EJECUTADA = "ejecutada"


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


@dataclass
class PuertaDeAprobacion:
    _acciones: dict = field(default_factory=dict)
    _numeracion: count = field(default_factory=lambda: count(1))

    def proponer(self, descripcion, parametros):
        accion = AccionPropuesta(next(self._numeracion), descripcion, dict(parametros))
        self._acciones[accion.identificador] = accion
        return accion

    def pendientes(self):
        return [a for a in self._acciones.values() if a.estado == PENDIENTE]

    def aprobar(self, identificador, persona):
        return self._decidir(identificador, persona, APROBADA)

    def rechazar(self, identificador, persona):
        return self._decidir(identificador, persona, RECHAZADA)

    def ejecutar(self, identificador, accion_real):
        accion = self._buscar(identificador)
        if accion.estado != APROBADA:
            raise AccionNoAprobada(f"La acción {identificador} está {accion.estado}, no aprobada")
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
