"""Google Académico: preparación local; nunca declara una inserción sin verificar.

Obra original: Víctor Estrada Díaz · https://estradad.es/
Licencias y condiciones: https://estradad.es/licencia.php
"""
import csv
import hashlib
import io
import json
import re
from pathlib import Path
from urllib.parse import quote, urlsplit, parse_qs


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path, text):
    if path.is_file() and path.read_text(encoding='utf-8') == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(text, encoding='utf-8')
    temporary.replace(path)


def _json(path, value):
    _write(path, json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def _inside(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Una ruta de Google Académico sale del proyecto.')
    return path


def _read(path, default):
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else default


def _title(source):
    text = source.read_text(encoding='utf-8-sig')
    # Los capítulos V originales tienen una cabecera de serie antes del título.
    article = re.search(r'(?m)^(?:ARTÍCULO|ARTICLE|ARTICOLO)\s+\d+[^\n]*', text)
    heading = re.search(r'(?m)^#\s+(.+)', text)
    value = article.group(0) if article else heading.group(1) if heading else next(
        (line.strip() for line in text.splitlines() if line.strip()), source.stem)
    return value.strip().replace('**', '')


def prepare(root, documents=None, *, web_verified=False):
    """Actualizar una cola idempotente después de publicar la web.

    No inicia sesión, no llama a Google y no publica documentación original.
    La opción de cada proyecto está en google_academico.json.
    """
    root = Path(root).resolve()
    config = _read(root / 'google_academico.json', {})
    if config.get('enabled') is not True:
        return {'status': 'DISABLED', 'project': root.name}
    base = config['pdf_base_url'].rstrip('/') + '/'
    parsed = urlsplit(base)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.query or parsed.fragment or parsed.username:
        raise ValueError('pdf_base_url debe ser una dirección HTTPS pública sin parámetros.')
    profile = config['profile_url']
    profile_parts = urlsplit(profile)
    if profile_parts.hostname != 'scholar.google.com' or not parse_qs(profile_parts.query).get('user'):
        raise ValueError('Falta un perfil válido de Google Académico.')
    if documents is None:
        documents = sorted({p for pattern in config.get('include', ['[A-Z][A-Z]_[0-9]*.md'])
                            for p in root.glob(pattern)})
    selected = []
    import fnmatch
    for item in documents:
        source = _inside(root, item)
        if not source.is_file() or source.suffix.lower() != '.md':
            raise FileNotFoundError('Falta una fuente Markdown seleccionada: ' + source.name)
        if not re.match(r'^[A-Z]{2}_', source.name):
            continue
        if any(fnmatch.fnmatchcase(source.name, pattern) for pattern in config.get('exclude', [])):
            continue
        selected.append(source)
    selected = sorted(set(selected))
    output = _inside(root, config.get('output_dir', 'google_academico'))
    receipts = _read(output / 'confirmaciones.json', {})
    from PackPublica.DocumentRegistry import load, spanish_document
    registry = load(root)["documentos"]
    rows = []
    seen_pdfs = {}
    seen_titles = {}
    for source in selected:
        relative = source.relative_to(root).as_posix()
        pdf = _inside(root, config.get('pdf_dir', 'pdfs')) / (source.stem + '.pdf')
        overrides = config.get('articles', {}).get(relative, {})
        original = spanish_document(source.name)
        registered = registry.get(original, {})
        if registered:
            overrides = dict(overrides, publication_date=registered['fecha_creacion'],
                             date_basis='Registro del original español: '+original,
                             first_archive_doi=registered.get('doi', ''))
        row = {
            'id': relative, 'title': overrides.get('title') or _title(source),
            'author': config['author'], 'project': root.name,
            'language': source.name[:2], 'source_sha256': _hash(source),
            'pdf_url': base + quote(pdf.name, safe=''),
            'publication_date': overrides.get('publication_date', ''),
            'date_basis': overrides.get('date_basis', ''),
            'first_archive_doi': overrides.get('first_archive_doi', ''),
            'first_archive_url': overrides.get('first_archive_url', ''),
            'corpus_doi': config.get('corpus_doi', ''),
            'profile_url': profile,
            'action': 'Comprobar si ya existe en el perfil antes de añadir o actualizar.',
        }
        row['issues'] = []
        if not row['publication_date']:
            row['issues'].append('PUBLICATION_DATE_NOT_VERIFIED')
        if not pdf.is_file():
            row['pdf_sha256'] = None
            row['status'] = 'NEEDS_PDF'
        else:
            row['pdf_sha256'] = _hash(pdf)
            row['status'] = 'REVIEW_PROFILE' if web_verified else 'AWAITING_WEB_PUBLICATION'
            if pdf.stat().st_mtime_ns < source.stat().st_mtime_ns:
                row['status'] = 'NEEDS_PDF_REBUILD'
        # Distintos idiomas son versiones que deben revisarse, no copias que borrar.
        title_key = (row['language'], ' '.join(row['title'].casefold().split()))
        pdf_key = (row['language'], row['pdf_sha256'])
        duplicate = seen_pdfs.get(pdf_key) if row['pdf_sha256'] else None
        duplicate = duplicate or seen_titles.get(title_key)
        if duplicate:
            row['duplicate_of'] = duplicate
            row['issues'].append('POSSIBLE_DUPLICATE_REQUIRES_REVIEW')
            row['action'] = 'No añadir otra ficha sin revisar la referencia indicada en duplicate_of.'
            if row['status'] in ('REVIEW_PROFILE', 'AWAITING_WEB_PUBLICATION'):
                row['status'] = 'POSSIBLE_DUPLICATE'
        seen_titles.setdefault(title_key, duplicate or relative)
        if row['pdf_sha256']:
            seen_pdfs.setdefault(pdf_key, duplicate or relative)
        fingerprint = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        row['fingerprint'] = fingerprint
        receipt = receipts.get(relative, {})
        if row['status'] == 'REVIEW_PROFILE' and receipt.get('fingerprint') == fingerprint:
            row['status'] = 'PROFILE_VERIFIED'
            row['citation_url'] = receipt['citation_url']
        rows.append(row)
    result = {'schema': 1, 'project': root.name, 'author': config['author'],
              'profile_url': profile, 'status': 'PREPARED',
              'automatic_profile_submission': False,
              'checks_still_required': [
                  'PUBLIC_HTTP_ACCESS: la copia FTP verificada no demuestra acceso HTTP público.',
                  'PROFILE_DUPLICATES: revisar el perfil y sus versiones en otros idiomas antes de añadir.',
                  'CLICKABLE_PDF_LINK: guardar el campo URL no garantiza que Google lo muestre.',
                  'SCHOLAR_INDEXING: ni la referencia ni Search Console acreditan indexación en Académico.',
              ],
              'note': 'Una URL guardada no garantiza un enlace pulsable ni indexación en Google.',
              'articles': rows}
    _json(output / 'pendientes.json', result)
    stream = io.StringIO(newline='')
    fields = ['id', 'language', 'title', 'author', 'publication_date', 'date_basis',
              'first_archive_doi', 'first_archive_url', 'pdf_url', 'status']
    writer = csv.DictWriter(stream, fields, extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    _write(output / 'pendientes.csv', stream.getvalue())
    pending = sum(row['status'] != 'PROFILE_VERIFIED' for row in rows)
    print(f'GOOGLE ACADÉMICO: {len(rows)} artículos preparados; {pending} por revisar en el perfil. '
          'No se ha realizado ninguna inserción automática.', flush=True)
    return result


def confirm(root, article_id, fingerprint, citation_url):
    """Registrar una comprobación humana explícita de una ficha del perfil.

    fingerprint debe ser la versión realmente comprobada. Una fuente o PDF
    posteriores invalidarán esa confirmación en la siguiente publicación.
    """
    root = Path(root).resolve()
    config = _read(root / 'google_academico.json', {})
    output = _inside(root, config.get('output_dir', 'google_academico'))
    queue = _read(output / 'pendientes.json', {})
    article = next((r for r in queue.get('articles', []) if r['id'] == article_id), None)
    if not article or article['fingerprint'] != fingerprint or article['status'] != 'REVIEW_PROFILE':
        raise ValueError('La referencia no está lista o cambió desde la revisión.')
    parsed = urlsplit(citation_url)
    query = parse_qs(parsed.query)
    expected_user = parse_qs(urlsplit(config['profile_url']).query)['user'][0]
    if (parsed.scheme != 'https' or parsed.hostname != 'scholar.google.com'
            or query.get('user') != [expected_user]
            or not query.get('citation_for_view', [''])[0].startswith(expected_user + ':')):
        raise ValueError('La confirmación necesita la ficha del artículo en el perfil configurado.')
    source = _inside(root, article_id)
    pdf = _inside(root, config.get('pdf_dir', 'pdfs')) / (source.stem + '.pdf')
    if _hash(source) != article['source_sha256'] or _hash(pdf) != article['pdf_sha256']:
        raise ValueError('El documento ha cambiado desde que se preparó la referencia.')
    receipts = _read(output / 'confirmaciones.json', {})
    citation_id = query['citation_for_view'][0]
    languages = {r['id']: r['language'] for r in queue['articles']}
    for existing_id, receipt in receipts.items():
        existing_citation = parse_qs(urlsplit(receipt['citation_url']).query).get('citation_for_view')
        if (existing_id != article_id and languages.get(existing_id) == article['language']
                and existing_citation == [citation_id]):
            raise ValueError('Esa ficha del mismo idioma ya está registrada para otra fuente; revisar el duplicado.')
    receipts[article_id] = {'fingerprint': fingerprint, 'citation_url': citation_url}
    _json(output / 'confirmaciones.json', receipts)
