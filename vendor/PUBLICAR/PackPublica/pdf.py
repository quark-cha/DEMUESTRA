from .logging import detail_print as print
from pathlib import Path
import tempfile
import os
from .base import Publicacion
from .modo_local import es_modo_local
from playwright.sync_api import sync_playwright

class Pdf(Publicacion):
    carpeta_salida = "pdfs"
    extension = ".pdf"

    def __init__(self, html_content=None, documento=None, page_size="6x9"):
        super().__init__(documento)
        self.contenido = html_content
        self.page_size = page_size

    def _escribir(self, fichero):
        if not self.contenido:
            raise ValueError("No hay contenido HTML para generar el PDF.")

        temp_html = None
        temp_pdf = None
        try:
            # 1. Crear el archivo temporal
            with tempfile.NamedTemporaryFile(
                mode='w', suffix='.html', prefix='pdf_temp_',
                delete=False, encoding='utf-8'
            ) as f:
                f.write(self.contenido)
                temp_html = Path(f.name)

            # 2. Convertir page_size a opciones de Playwright
            # Ej: "6x9" -> {"width": "6in", "height": "9in"}
            if "x" in self.page_size:
                w, h = self.page_size.split("x")
                pdf_kwargs = {
                    "width": f"{w.strip()}in",
                    "height": f"{h.strip()}in",
                    "print_background": True  # Fuerza colores/fondos CSS
                }
            else:
                # Si es "A4", "Letter", etc.
                pdf_kwargs = {"format": self.page_size, "print_background": True}

            # 3. Generar el PDF con Playwright
            with sync_playwright() as p:
                # Lanza Chromium en modo headless (por defecto)
                browser = p.chromium.launch()
                # Crea un contexto con viewport personalizado (opcional)
                context = browser.new_context(viewport={"width": 1200, "height": 800})
                if es_modo_local():
                    context.route("http://**", lambda route: route.abort())
                    context.route("https://**", lambda route: route.abort())
                page = context.new_page()
                
                # ¡Cuidado! Si tu HTML tiene CSS/JS relativos, con file:// fallarán.
                # Solución: pasar el contenido directamente con set_content()
                # Es MÁS RÁPIDO y evita rutas relativas.
                page.emulate_media(media='print')
                timeout = int(os.getenv('PUBLICAR_PDF_ASSET_TIMEOUT_MS', '120000'))
                page.set_content(self.contenido, wait_until='domcontentloaded', timeout=timeout)
                # No esperar al silencio global de la red: importa que las imágenes
                # y las fuentes que se van a imprimir hayan terminado de cargar.
                ready = """() => document.fonts.status === 'loaded' &&
                    Array.from(document.images).every(image => image.complete)"""
                try:
                    page.wait_for_function(ready, timeout=timeout)
                except Exception as exc:
                    pending = page.evaluate("""() => ({
                        images: Array.from(document.images).filter(image => !image.complete)
                            .map(image => image.currentSrc || image.src),
                        fonts: document.fonts.status
                    })""")
                    raise RuntimeError(f'PDF pendiente de recursos tras {timeout / 1000:g}s: {pending}') from exc
                failed = page.evaluate("""() => Array.from(document.images)
                    .filter(image => image.getAttribute('src') && image.naturalWidth === 0)
                    .map(image => image.currentSrc || image.src)""")
                if failed:
                    raise RuntimeError('Imágenes que no pudieron cargarse para el PDF: ' + ', '.join(failed))
                
                # Alternativa si necesitas sí o sí file:// (por recursos externos):
                # page.goto(f"file://{temp_html.resolve()}")
                
                # Reemplazar la salida solo cuando Chromium haya creado el PDF completo.
                with tempfile.NamedTemporaryFile(dir=Path(fichero).parent, prefix='pdf_ready_',
                                                 suffix='.pdf', delete=False) as stream:
                    temp_pdf = Path(stream.name)
                page.pdf(path=str(temp_pdf), **pdf_kwargs)
                if temp_pdf.stat().st_size == 0:
                    raise RuntimeError('Chromium no generó contenido PDF.')
                os.replace(temp_pdf, fichero)
                browser.close()
                
                # Cierre automático al salir del with
                # browser.close() se llama implícitamente al salir del with de sync_playwright

            print(f"  ✅ PDF generado con Chromium: {fichero.resolve()}")

        except Exception as e:
            print(f"  ❌ Error generando PDF: {e}")
            raise
        finally:
            # 4. LIMPIEZA CRÍTICA: Borrar el HTML temporal para no acumular basura
            if temp_html and temp_html.exists():
                temp_html.unlink()
            if temp_pdf and temp_pdf.exists():
                temp_pdf.unlink()

