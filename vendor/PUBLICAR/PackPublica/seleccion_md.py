"""Cabecera del autor; selección formal centralizada en PUBLICAR.

Ejemplos: # ES_52: Descripción y # ES_52_00: Descripción.
Solo la primera línea habilita formatos formales; el prefijo negativo los excluye.
Autor: Víctor Estrada Díaz · https://estradad.es/licencia.php
"""
from pathlib import Path
import re

PATRON_CABECERA = re.compile(
    r"^# (?P<excluida>-)?(?P<idioma>[A-Za-z]{2})_(?P<articulo>[0-9]+)"
    r"(?:_(?P<subarticulo>[0-9]+))?:[ \t]+(?P<descripcion>\S.*)$"
)


def analizar_cabecera(primera_linea):
    match = PATRON_CABECERA.fullmatch(primera_linea.rstrip("\r\n"))
    if match is None:
        return None
    result = match.groupdict()
    result['idioma'] = result['idioma'].upper()
    result['formal'] = not bool(result['excluida'])
    return result


def es_markdown_demostracion(ruta):
    ruta = Path(ruta)
    if ruta.suffix.lower() != ".md":
        return False
    try:
        with ruta.open(encoding="utf-8-sig") as fuente:
            cabecera = analizar_cabecera(fuente.readline())
    except FileNotFoundError:
        return False
    return bool(cabecera and cabecera['formal'])


def exigir_fuente_demostracion(ruta):
    if not es_markdown_demostracion(ruta):
        raise ValueError(f"{Path(ruta).name}: No es un archivo para demostracion")
