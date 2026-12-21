"""La configuración del repositorio no se puede quedar atrás sin que una prueba lo diga.

Plantilla del plugin guardrails: copiar en tests/. Cada prueba vigila una deriva real: documentos que
citan rutas que ya no existen, un mapa de specs con enlaces rotos y una memoria que crece sin que
nadie lo decida. Ajustar las constantes de arriba al proyecto.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DOCUMENTOS_DE_REGLAS = ("AGENTS.md", "CLAUDE.md")
MAPA_DE_SPECS = RAIZ / "specs" / "MAPA.md"
MEMORIA = RAIZ / "MEMORY.md"
MAX_LINEAS_DE_MEMORIA = 50
ENLACE_DE_MARKDOWN = re.compile(r"\]\(([^)\s#]+)")
RUTA_ENTRE_COMILLAS_INVERSAS = re.compile(
    r"`((?:docs|specs|deploy|scripts|src|app|backend|frontend|tests)/[^`\s]+)`"
)
SIN_COMPROBAR = ("<", "*", "...", "{")


def _rutas_que_cita(documento):
    citadas = RUTA_ENTRE_COMILLAS_INVERSAS.findall(documento.read_text(encoding="utf-8"))
    return sorted({ruta for ruta in citadas if not any(m in ruta for m in SIN_COMPROBAR)})


def _enlaces_locales(documento):
    enlaces = ENLACE_DE_MARKDOWN.findall(documento.read_text(encoding="utf-8"))
    return [enlace for enlace in enlaces if not enlace.startswith(("http", "mailto"))]


def test_las_rutas_que_citan_los_documentos_de_reglas_existen():
    inexistentes = [
        f"{nombre}: {ruta}"
        for nombre in DOCUMENTOS_DE_REGLAS
        if (RAIZ / nombre).exists()
        for ruta in _rutas_que_cita(RAIZ / nombre)
        if not (RAIZ / ruta).exists()
    ]
    assert inexistentes == [], f"Rutas citadas que ya no existen: {inexistentes}"


def test_cada_enlace_del_mapa_de_specs_apunta_a_un_archivo_que_existe():
    if not MAPA_DE_SPECS.exists():
        return
    rotos = [
        enlace
        for enlace in _enlaces_locales(MAPA_DE_SPECS)
        if not (MAPA_DE_SPECS.parent / enlace).resolve().exists()
    ]
    assert rotos == [], f"specs/MAPA.md enlaza archivos que no existen: {rotos}"


def test_la_memoria_del_proyecto_no_pasa_del_limite_de_lineas():
    lineas = len(MEMORIA.read_text(encoding="utf-8").splitlines())
    assert lineas <= MAX_LINEAS_DE_MEMORIA, (
        f"MEMORY.md tiene {lineas} líneas; el límite es {MAX_LINEAS_DE_MEMORIA}"
    )
