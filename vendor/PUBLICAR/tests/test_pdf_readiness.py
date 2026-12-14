"""PDF preparado por recursos visibles, sin esperar a networkidle."""
import ast
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import Mock, patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = Path(__file__).resolve().parent
ROOT = Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED')
STAGED = (HERE / 'pdf.py').is_file()
sys.path.insert(0, str(ROOT / 'PUBLICAR'))
with patch('requests.get', return_value=Mock(status_code=200, text='Test license')):
    spec = importlib.util.spec_from_file_location('PackPublica.pdf_candidate', HERE / 'pdf.py' if STAGED else HERE.parent / 'PackPublica/pdf.py')
    pdf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pdf)

class PdfReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name) / 'test.pdf'
        self.target.write_bytes(b'previous completed PDF')
        self.page = Mock()
        self.page.evaluate.return_value = []
        self.browser = Mock()
        self.browser.new_context.return_value.new_page.return_value = self.page
        playwright = Mock()
        playwright.chromium.launch.return_value = self.browser
        self.fake = Mock()
        self.fake.__enter__ = Mock(return_value=playwright)
        self.fake.__exit__ = Mock(return_value=False)

    def render(self):
        with patch.object(pdf, 'sync_playwright', return_value=self.fake):
            pdf.Pdf('<p>Test</p>')._escribir(self.target)

    def test_dom_and_resources_are_required_without_networkidle(self):
        self.page.pdf.side_effect = lambda **options: Path(options['path']).write_bytes(b'%PDF fixture')
        self.render()
        self.assertEqual(self.page.set_content.call_args.kwargs['wait_until'], 'domcontentloaded')
        self.page.wait_for_function.assert_called_once()
        self.assertIn('document.fonts.status', self.page.wait_for_function.call_args.args[0])
        self.assertIn('image.complete', self.page.wait_for_function.call_args.args[0])
        self.assertEqual(self.target.read_bytes(), b'%PDF fixture')
        self.browser.close.assert_called_once()

    def test_failed_image_never_replaces_previous_pdf(self):
        self.page.evaluate.return_value = ['https://example.invalid/figure.svg']
        with self.assertRaisesRegex(RuntimeError, 'Imágenes que no pudieron cargarse'):
            self.render()
        self.page.pdf.assert_not_called()
        self.assertEqual(self.target.read_bytes(), b'previous completed PDF')

    def test_resource_timeout_names_pending_image_and_preserves_pdf(self):
        self.page.wait_for_function.side_effect = TimeoutError('still loading')
        self.page.evaluate.return_value = {'images': ['figure.svg'], 'fonts': 'loaded'}
        with self.assertRaisesRegex(RuntimeError, 'figure.svg'):
            self.render()
        self.assertEqual(self.target.read_bytes(), b'previous completed PDF')

    def test_partial_pdf_write_does_not_replace_previous_pdf(self):
        def fail(**options):
            Path(options['path']).write_bytes(b'partial')
            raise RuntimeError('Chromium interrupted')
        self.page.pdf.side_effect = fail
        with self.assertRaisesRegex(RuntimeError, 'Chromium interrupted'):
            self.render()
        self.assertEqual(self.target.read_bytes(), b'previous completed PDF')
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])

    def test_browser_can_print_with_unrelated_background_request_still_open(self):
        release = threading.Event()
        requested = threading.Event()
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requested.set()
                release.wait(10)
                try:
                    self.send_response(200)
                    self.end_headers()
                except OSError:
                    pass
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            document = f'''<html><head><base href="http://127.0.0.1:{port}/"></head>
                <body><h1>PDF local de prueba</h1><p>Fórmula: x = 1.</p>
                <script>fetch('/busy').catch(()=>{{}})</script></body></html>'''
            with patch.dict('os.environ', {'PUBLICAR_PDF_ASSET_TIMEOUT_MS': '3000'}):
                pdf.Pdf(document)._escribir(self.target)
            self.assertTrue(requested.wait(1))
            self.assertFalse(release.is_set())
            self.assertTrue(self.target.read_bytes().startswith(b'%PDF-'))
        finally:
            release.set()
            server.shutdown()
            server.server_close()

    def test_uniholog_stops_before_remote_phases_if_generation_failed(self):
        source = HERE / 'uni_publica.py' if STAGED else ROOT / 'UNIHOLOG/publica.py'
        tree = ast.parse(source.read_text(encoding='utf-8-sig'))
        block = next(n for n in ast.walk(tree) if isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp) and ast.unparse(n.test) == 'TEST & 1 or TEST & 2')
        fake = Mock()
        fake.documento.md = Path('ES_failed.md')
        fake.html.side_effect = RuntimeError('PDF failed')
        namespace = dict(TEST=2, PAGE_SIZE='6x9', Libro=type('Libro', (), {}),
                         md_objects=[fake], print=Mock(), document_work=lambda source: contextlib.nullcontext())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(SystemExit, 'Publicación detenida'):
            exec(compile(ast.Module(body=[block], type_ignores=[]), '<test>', 'exec'), namespace)

    def test_registry_input_is_excluded_from_publication_without_deleting_it(self):
        source = HERE / 'uni_publica.py' if STAGED else ROOT / 'UNIHOLOG/publica.py'
        tree = ast.parse(source.read_text(encoding='utf-8-sig'))
        selection = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign)
                         and any(isinstance(t, ast.Name) and t.id == 'md_objects' for t in n.targets)
                         and isinstance(n.value, ast.ListComp))
        original = types.SimpleNamespace(documento=types.SimpleNamespace(md=Path('original.md')))
        current = types.SimpleNamespace(documento=types.SimpleNamespace(md=Path('ES_4_proton.md')))
        namespace = {'md_objects': [original, current]}
        exec(compile(ast.Module(body=[selection], type_ignores=[]), '<test>', 'exec'), namespace)
        self.assertEqual(namespace['md_objects'], [current])

if __name__ == '__main__':
    unittest.main()
