"""Procedencia de derivados de PUBLICAR.

Autor: Víctor Estrada Díaz. https://estradad.es/licencia.php
La procedencia acredita generación, nunca validez matemática.
"""
import json
import os
from uuid import uuid4
from pathlib import Path
from .incremental import digest, generator_signature
from .seleccion_md import exigir_fuente_demostracion


def recibo_derivado(target):
    target = Path(target)
    return target.parent / 'logs' / 'publicar_procedencia' / (target.name + '.json')


def registrar_derivado(source, target, expected_source_sha256=None):
    source, target = Path(source), Path(target)
    exigir_fuente_demostracion(source)
    source_hash = digest(source.read_bytes())
    if expected_source_sha256 is not None and source_hash != expected_source_sha256:
        raise RuntimeError('El MD cambio durante la traduccion; no se acredita el derivado.')
    generation = os.environ.get('PUBLICAR_BUILD_ID')
    if not generation:
        generation = uuid4().hex
        os.environ['PUBLICAR_BUILD_ID'] = generation
    record = {
        'protocol': 'PUBLICAR_MD_FORMAL_V1',
        'generation_id': generation,
        'source_sha256': source_hash,
        'generator_sha256': generator_signature(),
        'artifact_sha256': digest(target.read_bytes()),
        'scope': 'GENERACION_DESDE_MD_NO_CERTIFICACION_MATEMATICA',
    }
    receipt = recibo_derivado(target)
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return receipt


def exigir_derivado(source, target):
    """Rechaza archivos sin procedencia o alterados; pide regenerar, no refuta."""
    source, target = Path(source), Path(target)
    exigir_fuente_demostracion(source)
    try:
        record = json.loads(recibo_derivado(target).read_text(encoding='utf-8'))
        valid = (isinstance(record, dict)
                 and record.get('protocol') == 'PUBLICAR_MD_FORMAL_V1'
                 and (not os.environ.get('PUBLICAR_BUILD_ID')
                      or record.get('generation_id') == os.environ['PUBLICAR_BUILD_ID'])
                 and record.get('source_sha256') == digest(source.read_bytes())
                 and record.get('generator_sha256') == generator_signature()
                 and record.get('artifact_sha256') == digest(target.read_bytes()))
    except (OSError, ValueError, UnicodeError):
        valid = False
    if not valid:
        raise ValueError(
            f'Procedencia de PUBLICAR no vigente para {target.name}. '
            'Regenerar desde el MD con PUBLICAR antes de evaluar. '
            'Este fallo del proceso no refuta el documento.')
    return record
