"""Conserva el principio metodológico declarado en el Markdown.

Autor: Víctor Estrada Díaz. https://estradad.es/licencia.php
El aviso es editorial: no constituye una premisa ni una prueba matemática.
"""
import re

HEADING = 'Apertura a la crítica y alcance de las pruebas'


def review_metadata(text, source):
    match = re.search(r'^## ' + re.escape(HEADING) + r'\s*\n(.*?)(?=^#{1,6} |^---\s*$|\Z)',
                      text, re.MULTILINE | re.DOTALL)
    if not match:
        return None
    return {'title': HEADING, 'text': match.group(1).strip(), 'source': str(source),
            'role': 'METHODOLOGICAL_NOTICE_NOT_A_PROOF_PREMISE'}


def review_comment(text, source, prefix):
    notice = review_metadata(text, source)
    if notice is None:
        return ''
    lines = [notice['title'], *notice['text'].splitlines()]
    return ''.join(f'{prefix} {line}\n' for line in lines)


def report_with_review(report, notice):
    if not notice or not notice.get('text'):
        return report
    title, newline, body = report.partition('\n')
    return title + '\n\n## ' + notice['title'] + '\n\n' + notice['text'] + '\n\n' + body.lstrip('\n')
