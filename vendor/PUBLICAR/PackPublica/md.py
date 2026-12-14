from .logging import detail_print as print
from pathlib import Path
import base64
from html import escape
import hashlib
import mimetypes
import re
print("PUBLICAR: cargando conversor LaTeX/Markdown...", flush=True)
try:
    import latex2mathml.converter
except ModuleNotFoundError as error:
    if error.name != "latex2mathml":
        raise
    import sys
    raise RuntimeError(
        "PUBLICAR necesita el paquete 'latex2mathml'.\n"
        f"Instalelo en este mismo Python con:\n  \"{sys.executable}\" -m pip install latex2mathml"
    ) from error
from markdown_it import MarkdownIt
from .html import Html
from .autoria import resolve_authors, author_html
from .seleccion_md import es_markdown_demostracion, exigir_fuente_demostracion
from .imagenes import resolver_imagen_local
from .incremental import BuildState, digest, source_signature
from .logging import document_operation
from .licencia_autor import html_final
print("PUBLICAR: conversor LaTeX/Markdown cargado.", flush=True)


class Md:

    def __init__(self, documento):
        self.documento = documento
        self.fichero = documento.md
        self._texto = None
        self._texto_override = False
        self._texto_signature = None
        self.forzado = False

    @property
    def texto(self):
        if getattr(self, '_texto_override', False):
            return self._texto
        signature = source_signature(self.fichero, getattr(self.documento, 'primary_md_only', False))
        if self._texto is None or self._texto_signature != signature:
            if hasattr(self.documento, '_contenido_completo'):
                self.documento._contenido_completo = None
            self._texto = self.documento.obtener_contenido_completo()
            self._texto_signature = signature
        return self._texto

    @texto.setter
    def texto(self, value):
        self._texto = value
        self._texto_override = True

    def obtener_idioma(self):
        """
        Obtiene el idioma del nombre del fichero.
        ES_ -> es, EN_ -> en, FR_ -> fr, DE_ -> de,
        IT_ -> it, PT_ -> pt, JP_ -> ja, ZH_ -> zh,
        RU_ -> ru, AR_ -> ar
        Sin prefijo vÃ¡lido: espaÃ±ol.
        """
        idiomas = {
            "ES": "es", "EN": "en", "FR": "fr", "DE": "de",
            "IT": "it", "PT": "pt", "JP": "ja", "ZH": "zh",
            "RU": "ru", "AR": "ar"
        }
        nombre = self.fichero.stem
        codigo = nombre[:2]
        separador = nombre[2:3]
        if separador == "_" and codigo in idiomas:
            return idiomas[codigo]
        return "es"

    @staticmethod
    def cuerpo_documento(texto):
        """Separar metadatos YAML iniciales de la vista, conservando el MD fuente."""
        match = re.match(r"\A\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", texto, re.DOTALL)
        if match and re.search(r"(?m)^(?:lang|title|author|date|abstract|keywords)\s*:", match.group(1)):
            return texto[match.end():]
        return texto

    def convertir_mathml(self, texto):
        """
        Convierte expresiones LaTeX a MathML W3C.
        Admite $formula$ y $$formula$$.
        """
        def conversion(match, display="inline"):
            latex = match.group(1)
            def text_with_math(block):
                parts = re.split(r"(?<!\\)\$", block.group(1))
                if len(parts) % 2 == 0:
                    return block.group(0)
                return "".join(r"\text{" + part + "}" if i % 2 == 0 else part
                               for i, part in enumerate(parts))
            latex = re.sub(r"\\text\{([^{}]*\$[^{}]*)\}", text_with_math, latex)
            # latex2mathml no consume los separadores & de aligned. Una tabla
            # sin delimitadores conserva las filas y su alineación matemática.
            def aligned_array(block):
                body = block.group(1)
                if r"\begin" in body:
                    return block.group(0)
                rows = re.split(r"\\\\(?:\[[^]]*\])?", body)
                columns = max(len(re.findall(r"(?<!\\)&", row)) + 1 for row in rows)
                if columns < 2:
                    return block.group(0)
                alignment = ("rl" * ((columns + 1) // 2))[:columns]
                return r"\begin{array}{" + alignment + "}" + body + r"\end{array}"
            latex = re.sub(r"\\begin\{aligned\}(.*?)\\end\{aligned\}",
                           aligned_array, latex, flags=re.DOTALL)
            mathml = latex2mathml.converter.convert(latex, display=display)
            # Garantizar namespace MathML W3C
            mathml = re.sub(
                r'<math\b(?![^>]*xmlns=)',
                '<math xmlns="http://www.w3.org/1998/Math/MathML"',
                mathml
            )
            return mathml

        # Proteger el MathML de bloque: la segunda pasada no debe interpretar
        # como Markdown los dólares que pertenecían a un texto dentro de TeX.
        blocks = []
        prefix = "@@PUBLICAR_MATHML_BLOCK_"
        while prefix in texto:
            prefix += "_"
        def protect_display(match):
            blocks.append(conversion(match, "block"))
            return prefix + str(len(blocks) - 1) + "@@"
        texto = re.sub(r'\$\$(.+?)\$\$', protect_display, texto, flags=re.DOTALL)
        # DespuÃ©s fÃ³rmulas inline
        texto = re.sub(r'\$(?!\$)(.+?)(?<!\$)\$', conversion, texto, flags=re.DOTALL)
        for i, block in enumerate(blocks):
            texto = texto.replace(prefix + str(i) + "@@", block)
        return texto

    def _configurar_imagenes_locales(self, renderer):
        """Embed document-relative images so relocated HTML and PDF keep them."""
        image_rule = renderer.renderer.rules["image"]
        directory = self.fichero.resolve().parent

        def image(tokens, idx, options, env):
            token = tokens[idx]
            source = token.attrGet("src") or ""
            path = resolver_imagen_local(source, directory, self.obtener_idioma())
            if path is not None:
                mime = mimetypes.guess_type(path.name)[0]
                if mime and mime.startswith("image/"):
                    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
                    token.attrSet("src", f"data:{mime};base64,{encoded}")
            return image_rule(tokens, idx, options, env)

        renderer.renderer.rules["image"] = image

    @document_operation
    def html(self, forzar=False, destino=None, guardar=True):
        """Reutilizar HTML vigente; un PDF u otro derivado ausente puede completarse."""
        state = BuildState(self.fichero, primary_only=getattr(self.documento, 'primary_md_only', False))
        self.documento._publicar_forzado = bool(forzar or self.forzado)
        options = {"renderer_version": 3}
        if getattr(self, '_texto_override', False):
            options['override'] = digest(self.texto.encode('utf-8'))
        html_obj = Html(self.documento)
        html_obj.origen = self
        html_obj.forzado = bool(forzar or self.forzado)
        html_obj._cache_options = options
        html_obj._build_state = state
        if destino is not None:
            html_obj._default_destination = Path(destino)
        destino = html_obj._destination()
        if state.current(destino, state.signature('Html', options), html_obj.forzado):
            html_obj.contenido = destino.read_text(encoding='utf-8')
            html_obj.reutilizado = True
            html_obj.logger.info('HTML vigente, sin conversión: %s', self.fichero)
            return html_obj
        authors_meta = author_html(resolve_authors(self.texto))

        # Si llegamos aquÃ­, hay que regenerar
        texto_modificado = self.cuerpo_documento(self.texto)

        # ConversiÃ³n propia de etiquetas internas
        texto_modificado = re.sub(
            r'<eq>(.*?)</eq>',
            r'$\1$',
            texto_modificado,
            flags=re.DOTALL
        )
        texto_modificado = re.sub(
            r'<eqn>(.*?)</eqn>',
            r'$$\1$$',
            texto_modificado,
            flags=re.DOTALL
        )

        # Eliminar etiquetas no HTML
        texto_modificado = re.sub(
            r'</?section>',
            '',
            texto_modificado
        )

        # LaTeX -> MathML W3C
        texto_modificado = self.convertir_mathml(texto_modificado)

        # Markdown -> HTML
        renderer = MarkdownIt("commonmark", {"html": True}).enable("table")
        self._configurar_imagenes_locales(renderer)
        cuerpo = renderer.render(texto_modificado)

        # Segunda protecciÃ³n MathML
        cuerpo = re.sub(
            r'<math\b(?![^>]*xmlns=)',
            '<math xmlns="http://www.w3.org/1998/Math/MathML"',
            cuerpo
        )

        idioma = self.obtener_idioma()

        # TÃ­tulo: usar primer encabezado o nombre del fichero
        titulo = self.fichero.stem
        match = re.search(r'^#\s+(.+)$', self.texto, re.MULTILINE)
        if match:
            titulo = match.group(1).strip()

        html_completo = f"""<!DOCTYPE html>
<html lang="{idioma}">
<head>
<meta charset="UTF-8">
{authors_meta}
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{escape(titulo)}</title>
<style>
body {{
    font-family: Georgia, serif;
    max-width: 900px;
    margin: 40px auto;
    padding: 20px;
    line-height: 1.6;
    background: #fcfcfc;
    color: #222;
}}
h1, h2, h3, h4 {{
    color: #1a1a1a;
}}
table {{
    border-collapse: collapse;
    width:100%;
    margin:20px 0;
}}
th, td {{
    border:1px solid #ccc;
    padding:8px 12px;
}}
th {{
    background:#f0f0f0;
}}
blockquote {{
    border-left:4px solid #0077cc;
    padding-left:16px;
}}
code {{
    background:#eee;
    padding:2px 6px;
}}
pre {{
    background:#f4f4f4;
    padding:12px;
    overflow-x:auto;
}}
img {{
    max-width:100%;
    height:auto;
}}
math {{
    font-size:1.1em;
}}
@page {{
    margin: 12mm 10mm;
}}
@media print {{
    body {{ max-width:none; margin:0; padding:0; background:white; }}
    h1, h2, h3, h4 {{ break-after:avoid-page; }}
    math[display="block"], img, tr {{ break-inside:avoid; }}
    p, li {{ orphans:3; widows:3; }}
    pre {{ white-space:pre-wrap; overflow-wrap:anywhere; overflow:visible; }}
}}
</style>
</head>
<body>
{cuerpo}
{html_final()}
</body>
</html>
"""

        html_obj.contenido = html_completo
        if guardar:
            html_obj.save(destino)

        return html_obj

    def json(self):
        self._exigir_fuente_demostracion()
        from .json import Json
        return Json(self)

    def lean(self):
        self._exigir_fuente_demostracion()
        from .lean import Lean
        return Lean(self)

    def prolog(self):
        self._exigir_fuente_demostracion()
        from .prolog import Prolog
        return Prolog(self)

    def _exigir_fuente_demostracion(self):
        exigir_fuente_demostracion(self.fichero)

    @document_operation
    def generar_derivados(
        self,
        page_size="6x9",
        generar_html=True,
        generar_pdf=True,
        generar_docx=True,
        generar_json=True,
        generar_lean=True,
        generar_prolog=True,
    ):
        md_antes = self.fichero.read_bytes()
        hash_md_antes = hashlib.sha256(md_antes).hexdigest()
        # Regla de oro del autor: la cabecera selecciona el conjunto formal;
        # un llamador no puede desactivarlo para un MD de demostracion.
        generar_json = generar_lean = generar_prolog = es_markdown_demostracion(self.fichero)

        resultados = {
            "html": None,
            "pdf": None,
            "docx": None,
            "json": None,
            "lean": None,
            "prolog": None,
        }

        errores_formales = []
        for formato, habilitado in (("json", generar_json), ("lean", generar_lean),
                                    ("prolog", generar_prolog)):
            if habilitado:
                try:
                    resultados[formato] = getattr(self, formato)().save()
                except Exception as error:
                    # Los traductores son independientes: un fallo no omite
                    # los siguientes ni convierte una salida anterior en actual.
                    errores_formales.append((formato, error))


        html_obj = None

        if generar_html or generar_pdf or generar_docx:
            html_obj = self.html() if generar_html else self.html(guardar=False)

            if html_obj is not None:
                if generar_html:
                    resultados["html"] = html_obj.save()

                if html_obj.contenido:
                    if generar_pdf:
                        resultados["pdf"] = html_obj.pdf(page_size=page_size).save()
                    if generar_docx:
                        resultados["docx"] = html_obj.docx().save()

        md_despues = self.fichero.read_bytes()
        hash_md_despues = hashlib.sha256(md_despues).hexdigest()
        if hash_md_despues != hash_md_antes:
            raise RuntimeError(
                f"La fuente {self.fichero.name} cambió durante la generación. "
                "Se conserva la versión actual y se cancela la publicación."
            )

        if errores_formales:
            error = errores_formales[0][1]
            error.publicar_derivados = resultados
            error.publicar_errores_formales = errores_formales
            raise error
        return resultados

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
