"""Documentos internos de Víctor Estrada Díaz que no deben publicarse en web.

https://estradad.es/licencia.php — conservar los originales locales.
"""
from pathlib import Path
import re


def is_internal_document(path):
    name = Path(path).name.casefold()
    if name in {'registro_documentos.json', 'registro_documentos.csv'}:
        return True
    name = re.sub(r'^[a-z]{2}[_-]', '', name)
    # Instrucciones del agente y sus derivados, incluso AGENTS.md.pdf.
    if re.match(r'^agents(?:[._-]|$)', name):
        return True
    stem = name
    while Path(stem).suffix.casefold() in {'.md', '.pdf', '.html', '.htm', '.txt', '.docx', '.odt', '.json'}:
        stem = Path(stem).stem
    return stem in {'original', 'registro_einstein_ved_limpio', 'prueba'}
