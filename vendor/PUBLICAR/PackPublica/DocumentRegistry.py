"""Registro local de primeras publicaciones. Autor: Víctor Estrada Díaz.
https://estradad.es/ · https://estradad.es/licencia.php
"""
import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import date
from pathlib import Path


def spanish_document(name):
    name = Path(name).name
    if not re.match(r'^[A-Z]{2}_', name):
        return None
    return 'ES_' + Path(name[3:]).with_suffix('.pdf').name


def load(root):
    path = Path(root) / 'registro_documentos.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {
        'autor': 'Víctor Estrada Díaz', 'web': 'https://estradad.es/',
        'licencia': 'https://estradad.es/licencia.php',
        'criterio': 'Primera fecha de registro conocida y documentada; no fecha de redacción. Una fila por original español.',
        'documentos': {}}


def save(root, entries):
    """Añadir originales; una nueva versión nunca reemplaza la primera fecha/hash."""
    root = Path(root)
    data = load(root)
    for name, entry in entries.items():
        if not name.startswith('ES_') or Path(name).name != name:
            raise ValueError('El registro solo admite originales españoles.')
        date.fromisoformat(entry['fecha_creacion'])
        data['documentos'].setdefault(name, entry)
    data['documentos'] = dict(sorted(data['documentos'].items()))
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, delimiter=';', lineterminator='\n')
    writer.writerow(['DOCUMENTO', 'FECHA-CREACION', 'HASHING'])
    for name, entry in data['documentos'].items():
        writer.writerow([name, entry['fecha_creacion'], entry.get('hash', '')])
    for filename, content in [('registro_documentos.json', json.dumps(data, ensure_ascii=False, indent=2)+'\n'),
                              ('registro_documentos.csv', stream.getvalue())]:
        path = root / filename
        if path.exists() and path.read_text(encoding='utf-8') == content:
            continue
        tmp = path.with_suffix(path.suffix+'.tmp')
        tmp.write_text(content, encoding='utf-8')
        tmp.replace(path)
    return data


def capture_published(root, record, directory):
    """Registrar solo PDF españoles incluidos en artefactos publicados y verificados.

    No registra borradores, no infiere ausencias históricas del registro local.
    Los documentos desconocidos de una colección previa quedan para revisión:
    podrían existir en versiones históricas aún no inventariadas.
    """
    root, directory = Path(root), Path(directory)
    if not (root / 'google_academico.json').exists():
        return None
    if record.get('submitted') is not True or record.get('state') != 'done':
        raise ValueError('Zenodo no confirma la publicación.')
    registry = load(root)
    config_path = root / 'google_academico.json'
    config = json.loads(config_path.read_text(encoding='utf-8-sig')) if config_path.exists() else {}
    # Solo los nombres comprobados como nuevos pueden recibir fecha automáticamente.
    new_names = set(config.get('new_zenodo_documents', []))
    registration_date = record.get('created', '')[:10]
    date.fromisoformat(registration_date)
    entries = {}
    for remote in record.get('files', []):
        name = remote.get('filename') or remote.get('key')
        if not name or Path(name).name != name:
            continue
        artifact = directory / name
        checksum = str(remote.get('checksum', '')).removeprefix('md5:')
        if not artifact.is_file() or hashlib.md5(artifact.read_bytes()).hexdigest() != checksum:
            raise ValueError('El archivo publicado no coincide con el local: '+name)
        candidates = {}
        if artifact.suffix.lower() == '.zip':
            with zipfile.ZipFile(artifact) as z:
                for member in z.namelist():
                    base = Path(member).name
                    if base.startswith('ES_') and base.endswith('.pdf'):
                        if base in candidates:
                            raise ValueError('PDF ambiguo dentro del ZIP: '+base)
                        candidates[base] = hashlib.sha256(z.read(member)).hexdigest()
        elif name.startswith('ES_') and name.endswith('.pdf'):
            candidates[name] = hashlib.sha256(artifact.read_bytes()).hexdigest()
        for doc, digest in candidates.items():
            if doc in registry['documentos'] or doc not in new_names:
                continue
            entries[doc] = {'fecha_creacion': registration_date, 'hash': 'sha256:'+digest,
                            'doi': record.get('doi', ''),
                            'evidencia': 'Documento declarado nuevo e incluido en publicación Zenodo verificada.'}
    return save(root, entries)
