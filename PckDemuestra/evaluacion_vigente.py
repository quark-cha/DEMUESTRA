"""Identifica las herramientas que produjeron una evaluación de DEMUESTRA.

Autor de la obra: Víctor Estrada Díaz. https://estradad.es/licencia.php
"""
import hashlib
import json
from pathlib import Path


def firma_herramientas(raiz):
    from PackPublica.incremental import generator_signature

    raiz = Path(raiz)
    paths = [raiz / 'publica.py', *sorted((raiz / 'PckDemuestra').glob('*.py'))]
    payload = {
        'publicar': generator_signature(),
        'evaluador': [(path.relative_to(raiz).as_posix(),
                       hashlib.sha256(path.read_bytes()).hexdigest())
                      for path in paths if path.is_file()],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode('utf-8')).hexdigest()
