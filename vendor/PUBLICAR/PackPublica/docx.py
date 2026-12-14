from .logging import detail_print as print
from pathlib import Path
import subprocess
import tempfile
import os
import shutil
import re
from .base import Publicacion
from .odt import Odt
from .artifact_metadata import office_authors

class Docx(Publicacion):
    carpeta_salida = "docxs"
    extension = ".docx"

    def __init__(self, html_content=None, documento=None):
        super().__init__(documento)
        self.contenido = html_content

    def _procesar_enlaces(self, html):
        """
        Convierte enlaces <a> que NO contienen imágenes en texto plano:
        "texto (url)".
        """
        def reemplazar(match):
            tag = match.group(0)
            if '<img' in tag:
                return tag
            href_match = re.search(r'href=["\']([^"\']+)["\']', tag)
            if not href_match:
                return tag
            url = href_match.group(1)
            text_match = re.search(r'>([^<]*)</a>', tag)
            if not text_match:
                return tag
            texto = text_match.group(1).strip()
            if not texto:
                texto = url
            return f"{texto} ({url})"
        
        patron = r'<a\b[^>]*>.*?</a>'
        return re.sub(patron, reemplazar, html, flags=re.DOTALL)

    def _escribir(self, fichero):
        if not self.contenido:
            raise ValueError("No hay contenido HTML para generar el DOCX.")

        # --- ÚNICO CAMBIO ---
        html_clean = self._procesar_enlaces(self.contenido)

        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.html', prefix='docx_',
            delete=False, encoding='utf-8'
        ) as f:
            f.write(html_clean)
            temp_html = Path(f.name)

        temp_docx = None
        ready_docx = None
        try:
            # Pandoc escribe en TEMP. El proceso de PUBLICAR entrega el archivo
            # completo al destino, evitando escrituras nativas directas sobre el
            # documento anterior y conservandolo si falla la conversion.
            with tempfile.NamedTemporaryFile(suffix='.docx', prefix='docx_pandoc_', delete=False) as output:
                temp_docx = Path(output.name)
            subprocess.run(
                ["pandoc", str(temp_html), "-o", str(temp_docx), "--mathml", "--wrap=preserve"],
                check=True,
                capture_output=True,
                timeout=300,
            )
            office_authors(temp_docx, self.documento)
            if not temp_docx.is_file() or temp_docx.stat().st_size == 0:
                raise RuntimeError("Pandoc no produjo un DOCX completo.")
            # Copiar mediante Python a la misma unidad del destino permite
            # sustituir atomicamente tambien proyectos situados en otra unidad.
            with tempfile.NamedTemporaryFile(dir=Path(fichero).parent, suffix='.docx',
                                             prefix='docx_ready_', delete=False) as output:
                ready_docx = Path(output.name)
            shutil.copyfile(temp_docx, ready_docx)
            os.replace(ready_docx, fichero)
            print(f"  ✅ DOCX generado con Pandoc: {fichero.resolve()}")
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"Error al generar DOCX:\n{e.stderr.decode()}")
        except subprocess.TimeoutExpired as e:
            raise TimeoutError(
                f"Pandoc superó el tiempo máximo al generar DOCX: {fichero}"
            ) from e
        except FileNotFoundError as e:
            if e.filename != "pandoc":
                raise
            raise RuntimeError(
                "PUBLICAR no encuentra Pandoc para generar el DOCX.\n"
                "Windows: winget install --id JohnMacFarlane.Pandoc --exact\n"
                "Debian/Ubuntu: sudo apt install pandoc\n"
                "macOS: brew install pandoc\n"
                "Reabra la terminal y compruebe: pandoc --version"
            ) from e
        finally:
            for temporary in (temp_html, temp_docx, ready_docx):
                if temporary is not None and temporary.exists():
                    temporary.unlink()

    def save(self, fichero=None):
        # ... (tu código original, sin cambios) ...
        docx_file = Path(super().save(fichero))
        docx_folder = docx_file.parent
        parts = list(docx_folder.parts)
        for i, part in enumerate(parts):
            if part == "docxs":
                parts[i] = "odts"
                break
        odt_folder = Path(*parts) if parts else Path("odts")
        odt_folder.mkdir(parents=True, exist_ok=True)

        print(f"  🔍 DOCX encontrado: {docx_file.resolve()}")

        odt_obj = Odt(docx_path=docx_file, documento=self.documento)
        odt_obj.origen = self.origen
        odt_obj.forzado = self._forced()
        odt_obj.carpeta_salida = str(odt_folder)
        odt_file = odt_folder / f"{docx_file.stem}.odt"
        odt_obj.save(odt_file)
        print(f"  ✅ ODT generado automáticamente desde DOCX: {odt_file.resolve()}")
        return docx_file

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
