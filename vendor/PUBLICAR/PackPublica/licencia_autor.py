"""Aviso de la licencia del autor; contenido editorial, nunca premisa formal."""
from html import escape
from pathlib import Path

AUTHOR = 'Víctor Estrada Díaz'
URL = 'https://estradad.es/licencia.php'
NOTICE = '''AUTORÍA, LICENCIAS Y CONDICIONES DE USO

AUTOR: VÍCTOR ESTRADA DÍAZ
WEB: https://estradad.es/
LICENCIA Y CONDICIONES DEL AUTOR: https://estradad.es/licencia.php

Todo tercero que utilice material original del autor debe reconocer expresamente
la autoría de Víctor Estrada Díaz, conservar la referencia a su obra y respetar
las licencias y condiciones éticas publicadas en la página indicada.
El autor considera no autorizado y contrario a sus condiciones todo uso que
omita la atribución exigida o incumpla su licencia ética. El acceso al material
no elimina estas condiciones ni concede autorización para otros usos.

TEXTOS: CC BY-NC-SA 4.0 — atribución, uso no comercial y compartir igual,
conforme al texto de la licencia aplicable.
CÓDIGO: HL3 — consultar sus condiciones y restricciones éticas en la página
de licencia del autor.

Queda estrictamente prohibido destinar el material original del autor a la
guerra, la dominación, la explotación, la vigilancia masiva, la discriminación
o cualquier uso contrario a los derechos humanos, a la dignidad humana o a los
principios éticos de su licencia.

Conservar la autoría, los avisos y las referencias a las licencias. Este aviso
no sustituye el texto completo enlazado ni cambia las licencias de materiales
de terceros.

Licencia y condiciones completas del autor:
https://estradad.es/licencia.php
'''


def comentario(prefix):
    return '\n'.join(prefix + (' ' + line if line else '') for line in NOTICE.strip().splitlines()) + '\n'


def html_final():
    paragraphs = [' '.join(block.splitlines()) for block in NOTICE.strip().split('\n\n')]
    body = '\n'.join('<p>' + escape(block) + '</p>' for block in paragraphs[1:])
    body = body.replace(escape(URL), f'<a href="{URL}">{URL}</a>')
    return ('<div id="publicar-licencia-autor" role="doc-endnotes" style="break-before:page; font-size:10pt; line-height:1.25;">\n'
            '<hr><h2>Autoría, licencias y condiciones de uso</h2>\n' + body + '\n</div>')


def metadatos():
    return {'author':AUTHOR, 'url':URL, 'text_license':'CC BY-NC-SA 4.0',
            'code_license':'HL3', 'scope':'MATERIAL_ORIGINAL_DEL_AUTOR',
            'role':'LEGAL_NOTICE_NOT_A_PROOF_PREMISE', 'notice':NOTICE.strip()}


def markdown_publicado(text):
    block = ('<!-- PUBLICAR_LICENCIA_AUTOR -->\n\n---\n\n'
             '## Autoría, licencias y condiciones de uso\n\n' + NOTICE)
    if text.rstrip().endswith(block.rstrip()):
        return text.rstrip() + '\n'
    return text + '\n\n' + block


def preparar_markdown_publicado(source, directory):
    """La copia de publicación lleva el aviso; la fuente nunca se sobrescribe."""
    source, directory = Path(source), Path(directory)
    destination = directory / source.name
    if destination.resolve() == source.resolve():
        raise ValueError('La copia de publicacion no puede sustituir el MD original.')
    directory.mkdir(parents=True, exist_ok=True)
    original = source.read_bytes()
    block = markdown_publicado('').encode('utf-8')
    content = original if original.endswith(block) else original + block
    if not destination.is_file() or destination.read_bytes() != content:
        destination.write_bytes(content)
    return destination

# Autor: Víctor Estrada Díaz — https://estradad.es/
# Código: HL3. Textos: CC BY-NC-SA 4.0.
# Licencia y condiciones éticas: https://estradad.es/licencia.php

# AUTORÍA, LICENCIAS Y CONDICIONES DE USO
#
# AUTOR: VÍCTOR ESTRADA DÍAZ
# WEB: https://estradad.es/
# LICENCIA Y CONDICIONES DEL AUTOR: https://estradad.es/licencia.php
#
# Todo tercero que utilice material original del autor debe reconocer expresamente
# la autoría de Víctor Estrada Díaz, conservar la referencia a su obra y respetar
# las licencias y condiciones éticas publicadas en la página indicada.
# El autor considera no autorizado y contrario a sus condiciones todo uso que
# omita la atribución exigida o incumpla su licencia ética. El acceso al material
# no elimina estas condiciones ni concede autorización para otros usos.
#
# TEXTOS: CC BY-NC-SA 4.0 — atribución, uso no comercial y compartir igual,
# conforme al texto de la licencia aplicable.
# CÓDIGO: HL3 — consultar sus condiciones y restricciones éticas en la página
# de licencia del autor.
#
# Queda estrictamente prohibido destinar el material original del autor a la
# guerra, la dominación, la explotación, la vigilancia masiva, la discriminación
# o cualquier uso contrario a los derechos humanos, a la dignidad humana o a los
# principios éticos de su licencia.
#
# Conservar la autoría, los avisos y las referencias a las licencias. Este aviso
# no sustituye el texto completo enlazado ni cambia las licencias de materiales
# de terceros.
#
# Licencia y condiciones completas del autor:
# https://estradad.es/licencia.php
