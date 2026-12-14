"""Pruebas locales: ninguna conexión de red ni publicación real."""
import contextlib
import ast
import hashlib
import json
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
ROOT = Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED')
STAGED = (HERE / 'engine_logging.py').is_file()
SOURCE = HERE if STAGED else HERE.parent / 'PackPublica'
PACKAGE = '_publication_visibility_test'
package = types.ModuleType(PACKAGE)
package.__path__ = [str(ROOT / 'PUBLICAR/PackPublica')]
sys.modules[PACKAGE] = package

def load(name, filename=None):
    spec = importlib.util.spec_from_file_location(PACKAGE + '.' + name, SOURCE / (filename or name + '.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module

log = load('logging', 'engine_logging.py' if STAGED else 'logging.py')
trace = load('trace')
web = load('WebPublisher')

class VisibilityTests(unittest.TestCase):
    def setUp(self):
        self.logger = patch.object(log, 'get_logger', return_value=Mock()).start()
        self.output = io.StringIO()
        self.console = contextlib.redirect_stdout(self.output)
        self.console.__enter__()

    def tearDown(self):
        self.console.__exit__(None, None, None)
        patch.stopall()

    def test_plan_explicitly_marks_disabled_destination(self):
        log.publication_plan('DEMUESTRA', web=True, zenodo=False)
        self.assertIn('ZENODO: desactivado en la configuración', self.output.getvalue())
        self.assertIn('WEB: previsto', self.output.getvalue())

    def test_details_stay_in_log_but_publication_link_is_visible(self):
        log.detail_print('detalle por archivo')
        self.assertEqual(self.output.getvalue(), '')
        log.publication_status('ZENODO', 'PUBLISHED', 'https://zenodo.org/records/123')
        self.assertIn('publicado y verificado', self.output.getvalue())
        self.assertIn('https://zenodo.org/records/123', self.output.getvalue())

    def test_draft_is_not_reported_as_published(self):
        log.publication_status('ZENODO', 'DRAFT', 'https://zenodo.org/deposit/123')
        self.assertIn('pendiente de publicar', self.output.getvalue())
        self.assertNotIn('publicado y verificado', self.output.getvalue())

    def test_failure_cannot_inherit_success_label(self):
        task = trace.TreeTrace('ZENODO')
        task.result.details['publication_status'] = 'PUBLISHED'
        task.start_destination()
        task.finish_destination('PARTIAL')
        self.assertIn('incompleto', self.output.getvalue())
        self.assertNotIn('publicado y verificado', self.output.getvalue())

    def test_web_url_is_derived_only_for_known_host(self):
        self.assertEqual(log.web_public_url('/estradad.es/teorias/pdf/UNIHOLOG'), 'https://estradad.es/teorias/pdf/UNIHOLOG/')
        self.assertEqual(log.web_public_url('/unknown/private'), '')

    def web_publisher(self, directory):
        publisher = web.WebPublisher(Mock(), directory, '/estradad.es/teorias/pdf/TEST')
        publisher.prepare_web_base = Mock(return_value=[])
        publisher.compute_local_hashes = Mock(return_value={'ES_test.pdf': 'hash'})
        publisher.compute_remote_hashes = Mock(return_value={'ES_test.pdf': 'hash'})
        publisher._verify_remote_hashes = Mock()
        return publisher

    def test_web_unchanged_summary_follows_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            publisher = self.web_publisher(directory)
            result = publisher.sync()
            publisher._verify_remote_hashes.assert_called_once()
            self.assertTrue(result['success'])
        self.assertIn('sin cambios; publicación verificada', self.output.getvalue())
        self.assertIn('https://estradad.es/teorias/pdf/TEST/', self.output.getvalue())

    def test_web_verification_failure_is_visible_without_success(self):
        with tempfile.TemporaryDirectory() as directory:
            publisher = self.web_publisher(directory)
            publisher._verify_remote_hashes.side_effect = RuntimeError('checksum')
            with self.assertRaises(RuntimeError):
                publisher.sync()
        self.assertIn('falló', self.output.getvalue())
        self.assertNotIn('publicación verificada', self.output.getvalue())

    def test_vcomputacion_reports_draft_and_published_distinctly(self):
        source = HERE / 'v_publicacion_remota.py' if STAGED else ROOT / 'V-COMPUTACION/publicacion_remota.py'
        tree = ast.parse(source.read_text(encoding='utf-8'))
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'publish_zenodo')
        client_module = types.ModuleType('PackPublica.ZenodoClient')
        client_module.ZenodoClient = Mock()
        client_module.ZenodoClient.return_value.BASE_URL = 'https://zenodo.org/api'
        patch.dict(sys.modules, {'PackPublica.ZenodoClient': client_module}).start()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'zenodo').mkdir()
            for submitted in (False, True):
                with self.subTest(submitted=submitted):
                    state = {'submitted': submitted, 'url': 'https://zenodo.org/records/123', 'doi': '10.test/123'}
                    record = {'id': 123, 'submitted': False, 'metadata': {'title': 'test'}}
                    request = Mock(side_effect=[[], record, [], record, record, []] + ([record] if submitted else []))
                    namespace = dict(Path=Path, hashlib=hashlib, json=json, TITLE='test',
                                     zenodo_request=request, zenodo_state=Mock(return_value=state),
                                     publication_status=log.publication_status)
                    exec(compile(ast.Module(body=[function], type_ignores=[]), '<test>', 'exec'), namespace)
                    self.output.seek(0)
                    self.output.truncate(0)
                    namespace['publish_zenodo'](root, [], {}, publish=submitted)
                    expected = 'publicado y verificado' if submitted else 'pendiente de publicar'
                    self.assertIn(expected, self.output.getvalue())
                    self.assertIn('https://zenodo.org/records/123', self.output.getvalue())

if __name__ == '__main__':
    unittest.main()
