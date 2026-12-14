"""Catálogo de la obra de Víctor Estrada Díaz, preparado desde sus fuentes.

https://estradad.es/ · https://estradad.es/licencia.php
Los nombres conservan los grupos; las cabeceras aportan títulos, no certificados.
"""
import hashlib
import json
import re
from pathlib import Path

from .publication_policy import is_internal_document
from .seleccion_md import analizar_cabecera

MANIFEST = 'catalogo_documentos.json'
TEMPLATE = Path(__file__).parent / 'web' / 'index.php'
NUMBER = re.compile(r'^([A-Za-z]{2})_(\d+)(?:_(\d+))?(?=[_. -]|$)')


def document_presentation(source, filename):
    """No modifica el Markdown ni habilita formatos formales."""
    source = Path(source)
    raw = source.read_bytes()
    text = raw.decode('utf-8-sig')
    match = NUMBER.match(Path(filename).stem)
    article = str(int(match[2])) if match else None
    subarticle = match[3] if match else None
    heading = re.search(r'^#\s+([^\r\n]+)', text, re.MULTILINE)
    title = ''
    if heading:
        literal = '# ' + heading[1].strip()
        fields = analizar_cabecera(literal)
        title = fields['descripcion'] if fields else re.sub(
            r'^-?[A-Za-z]{2}_\d+(?:_\d+)*\s*[:：—–-]\s*', '', heading[1].strip())
        title = title.replace('**', '').replace('`', '')
    verification = None
    link = re.search(r'^\*\*([^*\r\n]+)\*\*[^\r\n]*?\]\((https://estradad\.es/teorias/pdf/DEMUESTRA/proyectos/[A-Za-z0-9_-]+/)\)', text, re.MULTILINE)
    if link:
        verification = {'label': link[1].strip().rstrip(':： '), 'url': link[2]}
    return {'title': title, 'article': article, 'subarticle': subarticle,
            'heading_id': article + ('_' + subarticle if subarticle is not None else '') if article else None,
            'verification': verification, 'source': source.name,
            'source_sha256': hashlib.sha256(raw).hexdigest()}


def prepare_catalog(project_root, output, pdfs, excluded=lambda path: False):
    """Preparar exclusivamente las entradas que el publicador va a distribuir."""
    root, output = Path(project_root), Path(output)
    documents = {}
    for pdf in sorted(map(Path, pdfs)):
        if not pdf.is_file() or pdf.is_symlink() or is_internal_document(pdf) or excluded(pdf):
            continue
        source = root / (pdf.stem + '.md')
        if not source.is_file() or source.is_symlink() or is_internal_document(source) or excluded(source):
            continue
        documents[pdf.name] = document_presentation(source, pdf.name)
    data = {'version': 1, 'autor': 'Víctor Estrada Díaz',
            'web': 'https://estradad.es/', 'licencia': 'https://estradad.es/licencia.php',
            'documents': documents}
    content = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    target = output / MANIFEST
    if not target.exists() or target.read_text(encoding='utf-8') != content:
        target.write_text(content, encoding='utf-8')
    return target


def catalog_template(source):
    """Un único catálogo ordinario; conservar las interfaces específicas."""
    source = Path(source)
    if source.name == 'index.php' and 'function parse_project_file(' in source.read_text(encoding='utf-8-sig'):
        return TEMPLATE
    return source
