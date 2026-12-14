"""Informes editoriales al final de PUBLICAR; no modifica resultados formales.
Autor: Víctor Estrada Díaz. https://estradad.es/licencia.php
"""
from pathlib import Path
import hashlib
import json

PREFIXES = ('LEAN_', 'PROLOG_', 'AUDITORIA_', 'CERTIFICADO_', 'NUMERICO_', 'TEMPORAL_', 'TRADUCCION_')


def fuentes_informes(proyecto, nombre):
    root = Path(proyecto)
    return sorted(p for p in root.glob('*.md')
                  if p.name.startswith(PREFIXES) and p.name.endswith(nombre + '.md'))


def generar_informes(proyecto, nombre):
    from PackPublica.documento import Documento
    from PackPublica.md import Md
    from PackPublica.licencia_autor import preparar_markdown_publicado
    root = Path(proyecto).resolve()
    records = []
    # Esta rama emite JSON de evaluacion: su informe editorial conserva su
    # alcance propio y no usa como sustituto el resultado de otra rama.
    json_report = root / ('PROLOG_JSON_' + nombre + '.json')
    if json_report.is_file():
        data = json.loads(json_report.read_text(encoding='utf-8'))
        text = '\n'.join([
            '# Evaluación Prolog desde el JSON inicial - ' + nombre, '',
            '## Veredicto', '', '**' + str(data.get('verdict', 'SIN EVALUAR')) + '**', '',
            'Fecha de la evaluación: `' + str(data.get('generated_on', '')) + '`',
            'Objetivo: `' + str(data.get('goal', '')) + '`',
            'Entrada: `' + str(data.get('input_file', '')) + '`',
            'SHA-256 de la entrada: `' + str(data.get('input_sha256', '')) + '`', '',
            '## Alcance', '', str(data.get('scope', '')), '',
            '## Salida del evaluador', '', '```text', str(data.get('output', '')).rstrip(), '```', '',
            'Informe editorial del resultado existente; no ejecuta una evaluación nueva.', ''
        ])
        from PackPublica.scientific_review import report_with_review
        text = report_with_review(text, data.get('scientific_review_notice'))
        (root / ('PROLOG_JSON_' + nombre + '.md')).write_text(text, encoding='utf-8')
    for source in fuentes_informes(root, nombre):
        original = source.read_bytes()
        html = Md(Documento(source)).html(forzar=True)
        # Presentacion A4 legible incluso para trazas y nombres largos.
        css = '<style>@media print {body {font-size:10pt;line-height:1.45} p {white-space:pre-line} code {overflow-wrap:anywhere} pre {font-size:8pt;line-height:1.3;white-space:pre-wrap;overflow-wrap:anywhere} table {table-layout:fixed} td,th {overflow-wrap:anywhere} h1 {font-size:20pt} h2 {font-size:15pt}}</style>'
        html.contenido = html.contenido.replace('</head>', css + '</head>')
        html.forzado = True
        pdf = html.pdf(page_size='A4')
        pdf.forzado = True
        target = pdf.save(source.with_suffix('.pdf'))
        audio = preparar_markdown_publicado(source, root / 'md')
        if source.read_bytes() != original:
            raise RuntimeError('La conversion editorial ha cambiado el informe fuente: ' + source.name)
        records.append({'source': source.name, 'source_sha256': hashlib.sha256(original).hexdigest(),
                        'pdf': target.name, 'pdf_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
                        'audio_md': audio.relative_to(root).as_posix()})
    primary = root / (nombre + '.md')
    if primary.is_file():
        preparar_markdown_publicado(primary, root / 'md')
    log = root / 'logs' / 'informes_editoriales.json'
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps({'scope': 'CONVERSION_EDITORIAL_NO_EVALUACION', 'author': 'Víctor Estrada Díaz',
                               'license': 'https://estradad.es/licencia.php', 'reports': records},
                              ensure_ascii=False, indent=2), encoding='utf-8')
    return records


def archivos_audio(proyecto, nombre):
    root = Path(proyecto)
    names = [nombre + '.md'] + [p.name for p in fuentes_informes(root, nombre)]
    return [root / 'md' / name for name in names
            if (root / 'md' / name).is_file() and (root / Path(name).with_suffix('.pdf')).is_file()]

# Autor: Víctor Estrada Díaz. https://estradad.es/
# Código HL3. Textos CC BY-NC-SA 4.0. Condiciones: https://estradad.es/licencia.php
